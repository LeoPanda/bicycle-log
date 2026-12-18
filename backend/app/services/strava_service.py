import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, status
from sqlmodel import Session, col, func, or_, select

from app.core.config import settings
from app.models.activity import Activity
from app.models.bike import Bike
from app.models.place import Place
from app.models.route import Route
from app.models.stay_log import StayLog
from app.models.sync_job import SyncJob
from app.schemas.activity import to_aware_utc
from app.schemas.strava import StravaSyncRequest
from app.services.elevation_service import save_elevation_profile_from_streams
from app.services.oauth_token_service import get_strava_refresh_token
from app.services.places_service import get_or_create_place_for_stop
from app.services.route_service import calculate_polyline_similarity
from app.services.stop_detection import detect_stops
from app.services.strava_client import (
    StravaRateLimitError,
    fetch_athlete_activities,
    fetch_strava_activity_detail,
    fetch_strava_gear,
    fetch_strava_streams,
    get_strava_access_token,
)
from app.services.strava_parser import (
    backfill_activity_endpoints,  # noqa: F401 - re-exported
    process_activity_endpoints,
)
from app.services.weather_service import fetch_and_save_weather

logger = logging.getLogger("app.services.strava")
JST = ZoneInfo("Asia/Tokyo")


def has_strava_credentials(session: Optional[Session] = None) -> bool:
    has_client = bool(settings.STRAVA_CLIENT_ID and settings.STRAVA_CLIENT_SECRET)
    if not has_client:
        return False
    if session is not None:
        return bool(get_strava_refresh_token(session))
    return bool(settings.STRAVA_REFRESH_TOKEN)


def _parse_strava_start_date_utc_naive(act_data: Dict[str, Any]) -> datetime:
    """Parse Strava start_date into UTC naive datetime for DB persistence."""
    raw_utc = act_data.get("start_date")
    if raw_utc:
        dt = datetime.fromisoformat(str(raw_utc).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)

    raw_local = act_data.get("start_date_local") or ""
    dt = datetime.fromisoformat(str(raw_local).replace("Z", "+09:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=JST)
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def select_candidate_activities(
    session: Session,
    raw_activities: List[Dict[str, Any]],
    skip_existing: bool,
    max_activities: int,
) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    for act_data in raw_activities:
        act_type = act_data.get("sport_type") or act_data.get("type")
        if act_type != "Ride":
            continue
        act_id = act_data.get("id")
        if act_id is None:
            continue
        if skip_existing and session.get(Activity, act_id) is not None:
            continue
        candidates.append(act_data)
        if len(candidates) >= max_activities:
            break
    return candidates


def _resolve_or_create_bike(
    session: Session,
    client: httpx.Client,
    access_token: str,
    gear_id: Optional[str],
    default_bike_id: Optional[int],
) -> Optional[int]:
    if gear_id:
        matched_bike = session.exec(
            select(Bike).where(
                or_(Bike.strava_gear_id == gear_id, Bike.bike_code == gear_id)
            )
        ).first()
        if matched_bike:
            return matched_bike.id

        gear_info = fetch_strava_gear(client, access_token, gear_id)
        gear_name = gear_info.get("name") if gear_info else None
        new_bike = Bike(
            bike_code=gear_id,
            name=str(gear_name) if gear_name else f"Strava Bike ({gear_id})",
            brand=gear_info.get("brand_name") if gear_info else None,
            model=gear_info.get("model_name") if gear_info else None,
            notes=gear_info.get("description") if gear_info else "Strava APIより自動登録",
            strava_gear_id=gear_id,
            registered_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        session.add(new_bike)
        session.commit()
        session.refresh(new_bike)
        return new_bike.id
    return default_bike_id


def _match_route_id(
    session: Session,
    act_id: int,
    act_name: str,
    summary_poly: Optional[str],
) -> Optional[int]:
    if not summary_poly:
        return None
    routes = session.exec(select(Route).where(Route.summary_polyline != None)).all()  # noqa: E711
    best_sim = 0.0
    matched_id: Optional[int] = None
    for route in routes:
        if not route.summary_polyline:
            continue
        sim = calculate_polyline_similarity(
            summary_poly,
            route.summary_polyline,
            label1=f"New Strava Act #{act_id} ('{act_name}')",
            label2=f"Route #{route.id} ('{route.name}')",
        )
        if sim >= 0.70 and sim > best_sim:
            best_sim = sim
            matched_id = route.id
    return matched_id


def _count_places(session: Session) -> int:
    return int(session.exec(select(func.count(col(Place.id)))).one() or 0)


def _sync_single_activity(
    session: Session,
    client: httpx.Client,
    access_token: str,
    act_data: Dict[str, Any],
    default_bike_id: Optional[int],
    req: StravaSyncRequest,
) -> Tuple[int, int, bool]:
    """Import one activity and optional enrichments, returning (stops_cnt, places_cnt, is_new)."""
    act_id = int(act_data["id"])
    start_date = _parse_strava_start_date_utc_naive(act_data)
    assigned_bike_id = _resolve_or_create_bike(
        session, client, access_token, act_data.get("gear_id"), default_bike_id
    )

    detail_data = fetch_strava_activity_detail(client, access_token, act_id)
    calories = None
    if detail_data:
        calories = detail_data.get("calories")
        if calories is None or calories == 0:
            calories = detail_data.get("kilojoules")
    if calories is None:
        calories = act_data.get("calories") or act_data.get("kilojoules")

    summary_poly = act_data.get("map", {}).get("summary_polyline", None)
    act_name = act_data.get("name", "Strava Ride")
    matched_route_id = (
        _match_route_id(session, act_id, act_name, summary_poly)
        if req.match_routes
        else None
    )

    existing = session.get(Activity, act_id)
    is_new = existing is None
    if existing:
        existing.name = act_name
        existing.bike_id = assigned_bike_id
        existing.route_id = matched_route_id or existing.route_id
        existing.start_date = start_date
        existing.distance = act_data.get("distance", 0.0)
        existing.moving_time = act_data.get("moving_time", 0)
        existing.elapsed_time = act_data.get("elapsed_time", 0)
        existing.total_elevation_gain = act_data.get("total_elevation_gain", 0.0)
        existing.calories = calories
        existing.summary_polyline = summary_poly
        existing.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        activity = existing
    else:
        activity = Activity(
            id=act_id,
            name=act_name,
            bike_id=assigned_bike_id,
            route_id=matched_route_id,
            start_date=start_date,
            distance=act_data.get("distance", 0.0),
            moving_time=act_data.get("moving_time", 0),
            elapsed_time=act_data.get("elapsed_time", 0),
            total_elevation_gain=act_data.get("total_elevation_gain", 0.0),
            calories=calories,
            summary_polyline=summary_poly,
        )
    session.add(activity)
    session.commit()
    session.refresh(activity)

    places_before = _count_places(session)
    detected_stops_count = 0

    streams: Dict[str, Any] = {}
    if req.detect_stops or req.fetch_elevation:
        streams = fetch_strava_streams(client, access_token, act_id, raise_on_error=False)

    if req.detect_stops and streams:
        latlng_stream = streams.get("latlng", {}).get("data", [])
        time_stream = streams.get("time", {}).get("data", [])
        if latlng_stream and time_stream:
            detected = detect_stops(latlng_stream, time_stream, start_date)
            for stop in detected:
                place = get_or_create_place_for_stop(
                    session, stop["stay_latitude"], stop["stay_longitude"]
                )
                stay_log = StayLog(
                    activity_id=activity.id,
                    place_id=place.id,
                    arrived_at=stop["arrived_at"],
                    left_at=stop["left_at"],
                    stay_duration_seconds=stop["stay_duration_seconds"],
                    stay_latitude=stop["stay_latitude"],
                    stay_longitude=stop["stay_longitude"],
                    stay_type="stop",
                    notes=f"{place.name}での滞在記録",
                )
                session.add(stay_log)
                detected_stops_count += 1
            session.commit()

    if req.detect_endpoints:
        detected_stops_count += process_activity_endpoints(session, activity)

    if req.fetch_elevation:
        save_elevation_profile_from_streams(session, activity.id, streams, commit=True)

    if req.fetch_weather:
        fetch_and_save_weather(session, activity.id, force=False)

    places_after = _count_places(session)
    return detected_stops_count, max(0, places_after - places_before), is_new


def execute_sync_job(session: Session, job: SyncJob, req: StravaSyncRequest) -> None:
    """Execute Strava sync for an async SyncJob with 1-activity commits."""
    if not has_strava_credentials(session):
        raise ValueError("Strava API credentials are missing.")

    bikes = session.exec(select(Bike)).all()
    default_bike_id = bikes[0].id if bikes else None
    existing_ids: Set[int] = (
        set(session.exec(select(Activity.id)).all()) if req.skip_existing else set()
    )

    with httpx.Client(timeout=30.0) as client:
        access_token = get_strava_access_token(client, session=session)
        raw_activities = fetch_athlete_activities(
            client,
            access_token,
            after_timestamp=job.after_ts or 0,
            before_timestamp=job.before_ts,
            existing_ids=existing_ids if req.skip_existing else None,
            max_new_rides=req.max_activities,
        )
        candidates = select_candidate_activities(
            session, raw_activities, req.skip_existing, req.max_activities
        )
        job.total_items = len(candidates)
        session.add(job)
        session.commit()

        for act_data in candidates:
            job.current_activity_name = act_data.get("name", "Strava Ride")
            session.add(job)
            session.commit()

            stops_delta, places_delta, is_new = _sync_single_activity(
                session, client, access_token, act_data, default_bike_id, req
            )
            job.processed_items += 1
            if is_new:
                job.new_count += 1
            job.detected_stops += stops_delta
            job.created_places += places_delta
            session.add(job)
            session.commit()


def sync_strava_activities(
    session: Session,
    limit_months: Optional[int] = None,
    all_time: bool = False,
    before_timestamp: Optional[int] = None,
) -> Dict[str, Any]:
    """Legacy synchronous entry point preserved for direct service callers."""
    if not has_strava_credentials(session):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava API credentials are missing.",
        )

    after_ts = 0
    if all_time or before_timestamp:
        req = StravaSyncRequest(mode="all", max_activities=100)
    elif limit_months:
        req = StravaSyncRequest(mode="days", days=30 * limit_months, max_activities=100)
        after_ts = max(0, int((datetime.now(timezone.utc) - timedelta(days=30 * limit_months)).timestamp()))
    else:
        req = StravaSyncRequest(mode="latest", max_activities=100)
        latest = session.exec(select(Activity).order_by(col(Activity.start_date).desc())).first()
        if latest:
            after_ts = max(0, int(to_aware_utc(latest.start_date).timestamp()) + 1)

    job = SyncJob(status="running", after_ts=after_ts or None, before_ts=before_timestamp)
    session.add(job)
    session.commit()
    session.refresh(job)

    try:
        execute_sync_job(session, job, req)
        return {
            "status": "success",
            "synced_activities": job.new_count,
            "detected_stops": job.detected_stops,
            "created_places": job.created_places,
        }
    except StravaRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
