import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException, status
from sqlmodel import Session

from app.models.activity import Activity
from app.models.elevation_profile import ActivityElevationProfile
from app.schemas.activity import ElevationPoint, ElevationProfileResponse
from app.services.polyline_utils import haversine_distance
from app.services.strava_client import (
    StravaClientError,
    StravaRateLimitError,
    fetch_strava_streams,
    get_strava_access_token,
    has_strava_credentials,
)

logger = logging.getLogger("app.services.elevation")

GRADE_COLOR_RULES: Dict[str, str] = {
    "lt_5": "#3B82F6",
    "5_to_10": "#EAB308",
    "10_to_15": "#EF4444",
    "gte_15": "#9333EA",
}


def get_grade_color(grade_pct: float) -> str:
    """Return hex color according to [REQ-F-V23-ELEV-003] half-open intervals."""
    if grade_pct < 5.0:
        return GRADE_COLOR_RULES["lt_5"]
    if grade_pct < 10.0:
        return GRADE_COLOR_RULES["5_to_10"]
    if grade_pct < 15.0:
        return GRADE_COLOR_RULES["10_to_15"]
    return GRADE_COLOR_RULES["gte_15"]


def _derive_distance_from_latlng(latlng_data: List[Any]) -> List[float]:
    if not latlng_data:
        return []
    distances: List[float] = [0.0]
    total = 0.0
    prev_pt: Optional[Tuple[float, float]] = None
    for item in latlng_data:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            distances.append(total)
            continue
        curr_pt = (float(item[0]), float(item[1]))
        if prev_pt is not None:
            total += haversine_distance(prev_pt, curr_pt)
            distances.append(total)
        prev_pt = curr_pt
    return distances[: len(latlng_data)]


def _compute_fallback_grades(dists: List[float], alts: List[float]) -> List[float]:
    n = len(dists)
    if n == 0:
        return []
    raw_grades: List[float] = [0.0]
    for i in range(1, n):
        dd = dists[i] - dists[i - 1]
        if dd < 10.0 or dd <= 0.0:
            raw_grades.append(0.0)
        else:
            da = alts[i] - alts[i - 1]
            raw_grades.append((da / dd) * 100.0)

    smoothed: List[float] = []
    for i in range(n):
        start_idx = max(0, i - 1)
        end_idx = min(n, i + 2)
        window = raw_grades[start_idx:end_idx]
        smoothed.append(round(sum(window) / len(window), 1))
    return smoothed


def build_elevation_profile_from_streams(streams: Dict[str, Any]) -> Dict[str, Any]:
    """Resample Strava streams to <=250 points and compute elevation/grade statistics."""
    altitude_data = (streams.get("altitude") or {}).get("data") or []
    distance_data = (streams.get("distance") or {}).get("data") or []
    grade_smooth_data = (streams.get("grade_smooth") or {}).get("data") or []

    if not distance_data:
        latlng_data = (streams.get("latlng") or {}).get("data") or []
        if latlng_data and altitude_data:
            distance_data = _derive_distance_from_latlng(latlng_data)

    pair_count = min(len(distance_data), len(altitude_data))
    valid_indices: List[int] = []
    for idx in range(pair_count):
        if distance_data[idx] is not None and altitude_data[idx] is not None:
            valid_indices.append(idx)

    if not valid_indices:
        return {
            "status": "no_data",
            "points": [],
            "min_elevation_m": None,
            "max_elevation_m": None,
            "max_grade_pct": None,
            "point_count": 0,
        }

    dists = [float(distance_data[idx]) for idx in valid_indices]
    alts = [float(altitude_data[idx]) for idx in valid_indices]

    total_distance_m = max(0.0, dists[-1])
    step_m = max(100.0, total_distance_m / 250.0)

    selected_pos: List[int] = [0]
    last_kept_d = dists[0]
    n = len(dists)
    for pos in range(1, n - 1):
        if dists[pos] - last_kept_d >= step_m:
            selected_pos.append(pos)
            last_kept_d = dists[pos]
    if n > 1 and selected_pos[-1] != n - 1:
        selected_pos.append(n - 1)
    if len(selected_pos) > 250:
        selected_pos = selected_pos[:249] + [selected_pos[-1]]

    sampled_dists = [dists[pos] for pos in selected_pos]
    sampled_alts = [alts[pos] for pos in selected_pos]

    has_grade_smooth = bool(grade_smooth_data) and all(
        valid_indices[pos] < len(grade_smooth_data)
        and grade_smooth_data[valid_indices[pos]] is not None
        for pos in selected_pos
    )
    if has_grade_smooth:
        sampled_grades = [
            round(float(grade_smooth_data[valid_indices[pos]]), 1)
            for pos in selected_pos
        ]
    else:
        sampled_grades = _compute_fallback_grades(sampled_dists, sampled_alts)

    points: List[Dict[str, float]] = [
        {
            "d": round(d_val, 1),
            "a": round(a_val, 1),
            "g": g_val,
        }
        for d_val, a_val, g_val in zip(sampled_dists, sampled_alts, sampled_grades, strict=True)
    ]

    return {
        "status": "ok",
        "points": points,
        "min_elevation_m": round(min(p["a"] for p in points), 1),
        "max_elevation_m": round(max(p["a"] for p in points), 1),
        "max_grade_pct": round(max(p["g"] for p in points), 1),
        "point_count": len(points),
    }


def elevation_model_to_response(model: ActivityElevationProfile) -> ElevationProfileResponse:
    """Convert ActivityElevationProfile ORM model into ElevationProfileResponse DTO."""
    points_raw: List[Dict[str, Any]] = []
    if model.profile_json:
        try:
            loaded = json.loads(model.profile_json)
            if isinstance(loaded, list):
                points_raw = loaded
        except json.JSONDecodeError as exc:
            logger.warning(f"Corrupt profile_json for activity {model.activity_id}: {exc}")

    return ElevationProfileResponse(
        activity_id=model.activity_id,
        status=model.status,  # type: ignore[arg-type]
        points=[ElevationPoint(**pt) for pt in points_raw],
        min_elevation_m=model.min_elevation_m,
        max_elevation_m=model.max_elevation_m,
        max_grade_pct=model.max_grade_pct,
        point_count=model.point_count,
        fetched_at=model.fetched_at,
    )


def get_elevation_profile_for_activity(
    session: Session,
    activity_id: int,
) -> Optional[ElevationProfileResponse]:
    """Pure DB read for cached elevation profile (no external API calls or DB writes)."""
    record = session.get(ActivityElevationProfile, activity_id)
    if not record:
        return None
    return elevation_model_to_response(record)


def _upsert_elevation_record(
    session: Session,
    activity_id: int,
    status_str: str,
    points: List[Dict[str, float]],
    min_elevation_m: Optional[float],
    max_elevation_m: Optional[float],
    max_grade_pct: Optional[float],
    point_count: int,
    commit: bool = True,
) -> ActivityElevationProfile:
    now_utc = datetime.now(timezone.utc)
    profile_json = json.dumps(points) if status_str == "ok" else None

    record = session.get(ActivityElevationProfile, activity_id)
    if record:
        record.status = status_str
        record.profile_json = profile_json
        record.min_elevation_m = min_elevation_m
        record.max_elevation_m = max_elevation_m
        record.max_grade_pct = max_grade_pct
        record.point_count = point_count
        record.fetched_at = now_utc
    else:
        record = ActivityElevationProfile(
            activity_id=activity_id,
            status=status_str,
            profile_json=profile_json,
            min_elevation_m=min_elevation_m,
            max_elevation_m=max_elevation_m,
            max_grade_pct=max_grade_pct,
            point_count=point_count,
            fetched_at=now_utc,
        )
    session.add(record)
    if commit:
        session.commit()
        session.refresh(record)
    return record


def save_elevation_profile_from_streams(
    session: Session,
    activity_id: int,
    streams: Dict[str, Any],
    commit: bool = True,
) -> ElevationProfileResponse:
    """Build elevation profile from pre-fetched Strava streams and persist to DB."""
    computed = build_elevation_profile_from_streams(streams)
    record = _upsert_elevation_record(
        session=session,
        activity_id=activity_id,
        status_str=computed["status"],
        points=computed["points"],
        min_elevation_m=computed["min_elevation_m"],
        max_elevation_m=computed["max_elevation_m"],
        max_grade_pct=computed["max_grade_pct"],
        point_count=computed["point_count"],
        commit=commit,
    )
    return elevation_model_to_response(record)


def fetch_and_save_elevation_profile(
    session: Session,
    activity_id: int,
    force: bool = False,
    client: Optional[httpx.Client] = None,
    access_token: Optional[str] = None,
) -> ElevationProfileResponse:
    """Fetch Strava streams on demand and persist elevation profile (with negative caching)."""
    activity = session.get(Activity, activity_id)
    if not activity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")

    if not force:
        existing = session.get(ActivityElevationProfile, activity_id)
        if existing and existing.status in ("ok", "no_data"):
            return elevation_model_to_response(existing)

    if not access_token and not has_strava_credentials(session):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava API credentials are missing.",
        )

    try:
        if client is not None:
            token = access_token or get_strava_access_token(client, session=session)
            streams = fetch_strava_streams(client, token, activity_id, raise_on_error=True)
        else:
            with httpx.Client(timeout=20.0) as local_client:
                token = access_token or get_strava_access_token(local_client, session=session)
                streams = fetch_strava_streams(local_client, token, activity_id, raise_on_error=True)
    except StravaRateLimitError:
        raise
    except StravaClientError as exc:
        logger.warning(f"Elevation stream fetch failed for activity {activity_id}: {exc}")
        record = _upsert_elevation_record(
            session=session,
            activity_id=activity_id,
            status_str="error",
            points=[],
            min_elevation_m=None,
            max_elevation_m=None,
            max_grade_pct=None,
            point_count=0,
            commit=True,
        )
        return elevation_model_to_response(record)

    return save_elevation_profile_from_streams(session, activity_id, streams, commit=True)
