import logging
import time
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
from fastapi import HTTPException, status
from sqlmodel import Session

from app.core.config import settings
from app.services.oauth_token_service import get_strava_refresh_token, save_strava_tokens

logger = logging.getLogger("app.services.strava_client")


class StravaRateLimitError(Exception):
    """Raised when Strava API returns HTTP 429 after exhausting retries."""

    def __init__(
        self,
        message: str = "Strava API rate limit exceeded",
        retry_after: Optional[int] = None,
    ):
        super().__init__(message)
        self.retry_after = retry_after


RateLimitExceeded = StravaRateLimitError


class StravaClientError(Exception):
    """Raised for non-rate-limit HTTP or network failures when strict mode is enabled."""


def has_strava_credentials(session: Optional[Session] = None) -> bool:
    has_client = bool(settings.STRAVA_CLIENT_ID and settings.STRAVA_CLIENT_SECRET)
    if not has_client:
        return False
    return bool(get_strava_refresh_token(session))


def _parse_rate_pair(header_val: Optional[str]) -> Optional[Tuple[int, int]]:
    if not header_val:
        return None
    parts = [p.strip() for p in header_val.split(",")]
    if len(parts) != 2:
        return None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None


def _inspect_rate_limit_headers(response: httpx.Response) -> None:
    usage = _parse_rate_pair(response.headers.get("X-RateLimit-Usage"))
    limit = _parse_rate_pair(response.headers.get("X-RateLimit-Limit"))
    if not usage or not limit:
        return

    short_usage, daily_usage = usage
    short_limit, daily_limit = limit
    short_ratio = (short_usage / short_limit) if short_limit > 0 else 0.0
    daily_ratio = (daily_usage / daily_limit) if daily_limit > 0 else 0.0

    if short_ratio >= 0.8 or daily_ratio >= 0.8:
        logger.warning(
            "Strava API rate limit approaching threshold: "
            f"15min={short_usage}/{short_limit}, daily={daily_usage}/{daily_limit}"
        )
    else:
        logger.debug(
            f"Strava API rate limit usage: 15min={short_usage}/{short_limit}, daily={daily_usage}/{daily_limit}"
        )


def _parse_retry_after(response: httpx.Response) -> Optional[float]:
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return max(0.0, float(raw.strip()))
    except ValueError:
        return None


def _request_with_rate_limit_retry(
    client: httpx.Client,
    method: str,
    url: str,
    max_retries: int = 3,
    **kwargs: Any,
) -> httpx.Response:
    """Execute HTTP request with X-RateLimit monitoring and 429 exponential/Retry-After backoff."""
    for attempt in range(max_retries + 1):
        res = client.request(method, url, **kwargs)
        _inspect_rate_limit_headers(res)

        if res.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
            return res

        retry_after = _parse_retry_after(res)
        if attempt >= max_retries:
            raise StravaRateLimitError(
                f"Strava API rate limit (429) exceeded after {max_retries} retries.",
                retry_after=int(retry_after) if retry_after is not None else None,
            )

        wait_seconds = min(retry_after, 60.0) if retry_after is not None else min(float(2**attempt), 30.0)
        logger.warning(
            f"Strava API returned 429 Too Many Requests (attempt {attempt + 1}/{max_retries}); "
            f"sleeping {wait_seconds:.1f}s before retry."
        )
        time.sleep(wait_seconds)

    raise StravaRateLimitError("Strava API rate limit exceeded.")


def get_strava_access_token(
    client: httpx.Client,
    session: Optional[Session] = None,
) -> str:
    refresh_token = get_strava_refresh_token(session)
    if not (settings.STRAVA_CLIENT_ID and settings.STRAVA_CLIENT_SECRET and refresh_token):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava API credentials are missing.",
        )

    token_url = "https://www.strava.com/oauth/token"
    token_params = {
        "client_id": settings.STRAVA_CLIENT_ID,
        "client_secret": settings.STRAVA_CLIENT_SECRET,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    t_res = _request_with_rate_limit_retry(client, "POST", token_url, data=token_params)
    if t_res.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Strava OAuth Token Exchange failed: {t_res.status_code} - {t_res.text}",
        )

    token_data = t_res.json()
    access_token = token_data["access_token"]
    new_refresh = token_data.get("refresh_token")
    expires_at = token_data.get("expires_at")

    if session is not None and new_refresh:
        save_strava_tokens(
            session=session,
            refresh_token=new_refresh,
            access_token=access_token,
            expires_at=expires_at,
        )

    return access_token


def fetch_athlete_activities(
    client: httpx.Client,
    access_token: str,
    after_timestamp: int = 0,
    before_timestamp: Optional[int] = None,
    existing_ids: Optional[Set[int]] = None,
    max_new_rides: Optional[int] = None,
) -> List[Dict[str, Any]]:
    acts_url = "https://www.strava.com/api/v3/athlete/activities"
    headers = {"Authorization": f"Bearer {access_token}"}
    real_activities: List[Dict[str, Any]] = []
    page = 1
    per_page = 100
    matched_new_rides = 0

    while True:
        params: Dict[str, Any] = {"per_page": per_page, "page": page}
        if after_timestamp > 0:
            params["after"] = after_timestamp
        if before_timestamp and before_timestamp > 0:
            params["before"] = before_timestamp

        a_res = _request_with_rate_limit_retry(
            client, "GET", acts_url, headers=headers, params=params
        )
        if a_res.status_code != 200:
            content_type = a_res.headers.get("content-type", "")
            err_detail = (
                a_res.json().get("message", a_res.text)
                if content_type.startswith("application/json")
                else a_res.text
            )
            raise HTTPException(
                status_code=a_res.status_code,
                detail=(
                    f"Strava Activities API error ({a_res.status_code}): {err_detail}. "
                    "Note: Ensure your Strava token has 'activity:read_all' or 'activity:read' scope."
                ),
            )

        page_activities = a_res.json()
        if not isinstance(page_activities, list) or len(page_activities) == 0:
            break

        real_activities.extend(page_activities)
        if max_new_rides is not None:
            for item in page_activities:
                act_type = item.get("sport_type") or item.get("type")
                act_id = item.get("id")
                if act_type == "Ride" and (existing_ids is None or act_id not in existing_ids):
                    matched_new_rides += 1
            if matched_new_rides >= max_new_rides:
                break

        if len(page_activities) < per_page:
            break
        page += 1

    return real_activities


def fetch_strava_streams(
    client: httpx.Client,
    access_token: str,
    activity_id: int,
    raise_on_error: bool = False,
) -> Dict[str, Any]:
    url = f"https://www.strava.com/api/v3/activities/{activity_id}/streams"
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {
        "keys": "latlng,time,moving,distance,altitude,grade_smooth",
        "key_by_type": "true",
    }
    try:
        res = _request_with_rate_limit_retry(
            client, "GET", url, headers=headers, params=params
        )
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, dict):
                return data
            if isinstance(data, list):
                result: Dict[str, Any] = {}
                for item in data:
                    if isinstance(item, dict) and "type" in item:
                        result[item["type"]] = item
                return result
        elif res.status_code == status.HTTP_404_NOT_FOUND:
            logger.info(f"Strava streams not found (404) for activity {activity_id}")
            return {}
        else:
            msg = f"Strava streams API returned status {res.status_code} for activity {activity_id}"
            logger.warning(msg)
            if raise_on_error:
                raise StravaClientError(msg)
    except StravaRateLimitError:
        raise
    except StravaClientError:
        raise
    except Exception as exc:
        logger.warning(f"Failed to fetch Strava streams for activity {activity_id}: {exc}")
        if raise_on_error:
            raise StravaClientError(str(exc)) from exc
    return {}


def fetch_strava_gear(
    client: httpx.Client,
    access_token: str,
    gear_id: str,
) -> Optional[Dict[str, Any]]:
    url = f"https://www.strava.com/api/v3/gear/{gear_id}"
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        res = _request_with_rate_limit_retry(client, "GET", url, headers=headers)
        if res.status_code == 200:
            return res.json()
        logger.warning(
            f"Strava Gear API returned status {res.status_code} for gear_id {gear_id}: {res.text}"
        )
    except StravaRateLimitError:
        raise
    except Exception as exc:
        logger.warning(f"Failed to fetch Strava gear {gear_id}: {exc}")
    return None


def fetch_strava_activity_detail(
    client: httpx.Client,
    access_token: str,
    activity_id: int,
) -> Optional[Dict[str, Any]]:
    url = f"https://www.strava.com/api/v3/activities/{activity_id}"
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        res = _request_with_rate_limit_retry(client, "GET", url, headers=headers)
        if res.status_code == 200:
            return res.json()
        logger.warning(
            f"Strava Activity Detail API returned status {res.status_code} for activity {activity_id}: {res.text}"
        )
    except StravaRateLimitError:
        raise
    except Exception as exc:
        logger.warning(f"Failed to fetch Strava activity detail for {activity_id}: {exc}")
    return None
