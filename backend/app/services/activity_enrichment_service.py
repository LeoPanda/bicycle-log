import inspect
from datetime import timezone
from typing import Any, Dict, List, Optional

from sqlmodel import Session, col, func, select

from app.models.activity import Activity
from app.models.bike import Bike
from app.models.stay_log import StayLog
from app.models.tag import ActivityTag, Tag
from app.schemas.activity import ActivityCreate, ActivityUpdate
from app.services import activity_service
from app.services.elevation_service import get_elevation_profile_for_activity
from app.services.weather_service import get_weather_for_activity


def normalize_activity_create_utc(act_in: ActivityCreate) -> ActivityCreate:
    """Convert aware start_date into UTC naive for Activity ORM compatibility."""
    if act_in.start_date.tzinfo is not None:
        utc_naive = act_in.start_date.astimezone(timezone.utc).replace(tzinfo=None)
        return act_in.model_copy(update={"start_date": utc_naive})
    return act_in


def normalize_activity_update_utc(act_in: ActivityUpdate) -> ActivityUpdate:
    """Convert aware start_date into UTC naive if provided in update payload."""
    if act_in.start_date is not None and act_in.start_date.tzinfo is not None:
        utc_naive = act_in.start_date.astimezone(timezone.utc).replace(tzinfo=None)
        return act_in.model_copy(update={"start_date": utc_naive})
    return act_in


def _batch_load_tags_by_activity(
    session: Session,
    activity_ids: List[int],
) -> Dict[int, List[Tag]]:
    if not activity_ids:
        return {}
    rows = session.exec(
        select(ActivityTag.activity_id, Tag)
        .join(Tag, col(ActivityTag.tag_id) == col(Tag.id))
        .where(col(ActivityTag.activity_id).in_(activity_ids))
        .order_by(col(Tag.name).asc())
    ).all()
    grouped: Dict[int, List[Tag]] = {aid: [] for aid in activity_ids}
    for act_id, tag in rows:
        grouped.setdefault(act_id, []).append(tag)
    return grouped


def _query_activities_filtered_by_tag(
    session: Session,
    tag_id: int,
    q: Optional[str],
    bike_id: Optional[int],
    sort_by: str,
    sort_order: str,
    page: int,
    per_page: int,
) -> Dict[str, Any]:
    if sort_by == "stay_count":
        stmt = (
            select(Activity, func.count(col(StayLog.id)).label("stay_cnt"))
            .join(ActivityTag, col(Activity.id) == col(ActivityTag.activity_id))
            .outerjoin(StayLog, col(Activity.id) == col(StayLog.activity_id))
            .where(ActivityTag.tag_id == tag_id)
        )
        if bike_id is not None:
            stmt = stmt.where(Activity.bike_id == bike_id)
        if q:
            stmt = stmt.where(col(Activity.name).like(f"%{q}%"))
        stmt = stmt.group_by(col(Activity.id))

        total = len(session.exec(stmt).all())
        order_expr = (
            func.count(col(StayLog.id)).asc()
            if sort_order == "asc"
            else func.count(col(StayLog.id)).desc()
        )
        offset = (page - 1) * per_page
        rows = session.exec(
            stmt.order_by(order_expr, col(Activity.start_date).desc())
            .offset(offset)
            .limit(per_page)
        ).all()
        activities = [row[0] for row in rows]
    else:
        stmt_plain = (
            select(Activity)
            .join(ActivityTag, col(Activity.id) == col(ActivityTag.activity_id))
            .where(ActivityTag.tag_id == tag_id)
        )
        if bike_id is not None:
            stmt_plain = stmt_plain.where(Activity.bike_id == bike_id)
        if q:
            stmt_plain = stmt_plain.where(col(Activity.name).like(f"%{q}%"))

        total = len(session.exec(stmt_plain).all())
        sort_col = col(getattr(Activity, sort_by, Activity.start_date))
        order_clause = sort_col.asc() if sort_order == "asc" else sort_col.desc()
        offset = (page - 1) * per_page
        activities = list(
            session.exec(stmt_plain.order_by(order_clause).offset(offset).limit(per_page)).all()
        )

    act_ids = [a.id for a in activities if a.id is not None]
    tags_map = _batch_load_tags_by_activity(session, act_ids)

    items: List[Dict[str, Any]] = []
    for act in activities:
        bike = session.get(Bike, act.bike_id) if act.bike_id else None
        stay_count = int(
            session.exec(
                select(func.count(col(StayLog.id))).where(StayLog.activity_id == act.id)
            ).one()
            or 0
        )
        act_dict = act.model_dump()
        act_dict["bike_name"] = bike.name if bike else "未設定"
        act_dict["stay_count"] = stay_count
        act_dict["tags"] = tags_map.get(act.id, [])
        items.append(act_dict)

    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page if total > 0 else 1,
    }


def list_activities_with_tag_support(
    session: Session,
    q: Optional[str] = None,
    bike_id: Optional[int] = None,
    tag_id: Optional[int] = None,
    sort_by: str = "start_date",
    sort_order: str = "desc",
    page: int = 1,
    per_page: int = 20,
) -> Dict[str, Any]:
    """List activities with optional tag_id filtering and batch-loaded tags."""
    sig_params = inspect.signature(activity_service.list_activities_data).parameters
    if "tag_id" in sig_params:
        result = activity_service.list_activities_data(
            session=session,
            q=q,
            bike_id=bike_id,
            tag_id=tag_id,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            per_page=per_page,
        )
    elif tag_id is not None:
        result = _query_activities_filtered_by_tag(
            session=session,
            tag_id=tag_id,
            q=q,
            bike_id=bike_id,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            per_page=per_page,
        )
    else:
        result = activity_service.list_activities_data(
            session=session,
            q=q,
            bike_id=bike_id,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            per_page=per_page,
        )

    items = result.get("items", [])
    if items and any("tags" not in item for item in items):
        act_ids = [item["id"] for item in items if "id" in item]
        tags_map = _batch_load_tags_by_activity(session, act_ids)
        for item in items:
            if "tags" not in item:
                item["tags"] = tags_map.get(item["id"], [])

    return result


def enrich_activity_detail(
    session: Session,
    detail: Dict[str, Any],
    activity_id: int,
) -> Dict[str, Any]:
    """Pure read-only DB enrichment for GET /api/activities/{activity_id}."""
    if "tags" not in detail:
        tags = list(
            session.exec(
                select(Tag)
                .join(ActivityTag, col(Tag.id) == col(ActivityTag.tag_id))
                .where(ActivityTag.activity_id == activity_id)
                .order_by(col(Tag.name).asc())
            ).all()
        )
        detail["tags"] = tags

    if "elevation_profile" not in detail or detail["elevation_profile"] is None:
        detail["elevation_profile"] = get_elevation_profile_for_activity(session, activity_id)

    if "weather" not in detail or detail["weather"] is None:
        detail["weather"] = get_weather_for_activity(session, activity_id)

    for stay in detail.get("stay_logs", []):
        if isinstance(stay, dict) and "stay_type" not in stay:
            stay["stay_type"] = "stop"

    return detail
