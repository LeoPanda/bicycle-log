import logging
from datetime import timedelta
from typing import Any, Dict, Optional

from sqlmodel import Session, col, select

from app.core.datetime_utils import utc_now_naive
from app.models.activity import Activity
from app.models.stay_log import StayLog
from app.services.places_service import get_or_create_place_for_stop
from app.services.route_service import decode_polyline

logger = logging.getLogger("app.services.strava_parser")


def process_activity_endpoints(
    session: Session,
    activity: Activity,
    force_update: bool = False,
) -> int:
    """
    Detects start and end points from activity.summary_polyline,
    fetches or creates Places via Google Places API / Double Caching,
    and registers 2 StayLog records (Start: 0s, Goal: 0s) using stay_type.
    Returns count of new/updated endpoint StayLog records (0, 1, or 2).
    """
    if not activity.summary_polyline:
        return 0

    coords = decode_polyline(activity.summary_polyline)
    if len(coords) < 2:
        return 0

    start_lat, start_lng = coords[0]
    end_lat, end_lng = coords[-1]

    existing_logs = session.exec(
        select(StayLog).where(
            StayLog.activity_id == activity.id,
            col(StayLog.stay_type).in_(["start", "end"]),
        )
    ).all()

    existing_start = next((log for log in existing_logs if log.stay_type == "start"), None)
    existing_end = next((log for log in existing_logs if log.stay_type == "end"), None)

    created_count = 0

    # 1. Start Point (StayLog)
    if existing_start is None or force_update:
        place_start = get_or_create_place_for_stop(session, start_lat, start_lng)
        start_time = activity.start_date
        if existing_start is not None:
            existing_start.place_id = place_start.id
            existing_start.arrived_at = start_time
            existing_start.left_at = start_time
            existing_start.stay_duration_seconds = 0
            existing_start.stay_latitude = start_lat
            existing_start.stay_longitude = start_lng
            existing_start.stay_type = "start"
            existing_start.notes = f"{place_start.name} (スタート地点)"
            existing_start.updated_at = utc_now_naive()
            session.add(existing_start)
        else:
            stay_start = StayLog(
                activity_id=activity.id,
                place_id=place_start.id,
                arrived_at=start_time,
                left_at=start_time,
                stay_duration_seconds=0,
                stay_latitude=start_lat,
                stay_longitude=start_lng,
                stay_type="start",
                notes=f"{place_start.name} (スタート地点)",
            )
            session.add(stay_start)
        created_count += 1

    # 2. End Point (StayLog)
    if existing_end is None or force_update:
        place_end = get_or_create_place_for_stop(session, end_lat, end_lng)
        elapsed = activity.elapsed_time if activity.elapsed_time else (activity.moving_time or 0)
        end_time = activity.start_date + timedelta(seconds=elapsed)
        if existing_end is not None:
            existing_end.place_id = place_end.id
            existing_end.arrived_at = end_time
            existing_end.left_at = end_time
            existing_end.stay_duration_seconds = 0
            existing_end.stay_latitude = end_lat
            existing_end.stay_longitude = end_lng
            existing_end.stay_type = "end"
            existing_end.notes = f"{place_end.name} (ゴール地点)"
            existing_end.updated_at = utc_now_naive()
            session.add(existing_end)
        else:
            stay_end = StayLog(
                activity_id=activity.id,
                place_id=place_end.id,
                arrived_at=end_time,
                left_at=end_time,
                stay_duration_seconds=0,
                stay_latitude=end_lat,
                stay_longitude=end_lng,
                stay_type="end",
                notes=f"{place_end.name} (ゴール地点)",
            )
            session.add(stay_end)
        created_count += 1

    if created_count > 0:
        session.commit()

    return created_count


def backfill_activity_endpoints(
    session: Session,
    all_activities: bool = True,
    limit_months: Optional[int] = None,
) -> Dict[str, Any]:
    """Backfills start and end stay logs for existing activities."""
    query = select(Activity)
    if not all_activities and limit_months:
        cutoff = utc_now_naive() - timedelta(days=30 * limit_months)
        query = query.where(Activity.start_date >= cutoff)

    activities = session.exec(query.order_by(col(Activity.start_date).desc())).all()
    total_processed = 0
    total_endpoints_created = 0

    for act in activities:
        created = process_activity_endpoints(session, act)
        if created > 0:
            total_endpoints_created += created
        total_processed += 1

    return {
        "status": "success",
        "processed_activities": total_processed,
        "created_endpoint_logs": total_endpoints_created,
    }
