from typing import Any, Dict, List, Optional, cast

from fastapi import HTTPException, status
from sqlalchemy.orm import QueryableAttribute, selectinload
from sqlmodel import Session, col, func, select

from app.core.datetime_utils import utc_now_naive
from app.models.activity import Activity
from app.models.place import Place
from app.models.stay_log import StayLog, StayLogImage
from app.models.tag import ActivityTag
from app.schemas.activity import ActivityCreate, ActivityUpdate
from app.schemas.stay_log import StayLogImageResponse
from app.services.image_service import delete_image_file


def list_activities_data(
    session: Session,
    q: Optional[str] = None,
    bike_id: Optional[int] = None,
    tag_id: Optional[int] = None,
    sort_by: str = "start_date",
    sort_order: str = "desc",
    page: int = 1,
    per_page: int = 20,
) -> Dict[str, Any]:
    if sort_by == "stay_count":
        stmt_with_cnt = select(Activity, func.count(col(StayLog.id)).label("stay_cnt")).outerjoin(
            StayLog, col(Activity.id) == col(StayLog.activity_id)
        )
        if tag_id is not None:
            stmt_with_cnt = stmt_with_cnt.join(
                ActivityTag, col(Activity.id) == col(ActivityTag.activity_id)
            ).where(ActivityTag.tag_id == tag_id)
        if bike_id is not None:
            stmt_with_cnt = stmt_with_cnt.where(Activity.bike_id == bike_id)
        if q:
            stmt_with_cnt = stmt_with_cnt.where(col(Activity.name).like(f"%{q}%"))
        stmt_with_cnt = stmt_with_cnt.group_by(col(Activity.id))

        total = int(session.exec(select(func.count()).select_from(stmt_with_cnt.subquery())).one() or 0)
        order_expr = (
            func.count(col(StayLog.id)).asc()
            if sort_order == "asc"
            else func.count(col(StayLog.id)).desc()
        )
        offset = (page - 1) * per_page
        rows = session.exec(
            stmt_with_cnt.options(selectinload(cast(QueryableAttribute[Any], Activity.bike)))
            .order_by(order_expr, col(Activity.start_date).desc())
            .offset(offset)
            .limit(per_page)
        ).all()
        activities = [row[0] for row in rows]
        stay_counts_map = {row[0].id: int(row[1] or 0) for row in rows if row[0].id is not None}
    else:
        statement = select(Activity)
        if tag_id is not None:
            statement = statement.join(
                ActivityTag, col(Activity.id) == col(ActivityTag.activity_id)
            ).where(ActivityTag.tag_id == tag_id)
        if bike_id is not None:
            statement = statement.where(Activity.bike_id == bike_id)
        if q:
            statement = statement.where(col(Activity.name).like(f"%{q}%"))

        total = int(session.exec(select(func.count()).select_from(statement.subquery())).one() or 0)

        sort_col = col(getattr(Activity, sort_by, Activity.start_date))
        order_clause = sort_col.asc() if sort_order == "asc" else sort_col.desc()
        offset = (page - 1) * per_page
        activities = list(
            session.exec(
                statement.options(selectinload(cast(QueryableAttribute[Any], Activity.bike)))
                .order_by(order_clause)
                .offset(offset)
                .limit(per_page)
            ).all()
        )
        act_ids = [a.id for a in activities if a.id is not None]
        stay_counts_map = {}
        if act_ids:
            cnt_rows = session.exec(
                select(StayLog.activity_id, func.count(col(StayLog.id)))
                .where(col(StayLog.activity_id).in_(act_ids))
                .group_by(col(StayLog.activity_id))
            ).all()
            stay_counts_map = {aid: int(cnt or 0) for aid, cnt in cnt_rows}

    results = []
    for act in activities:
        act_dict = act.model_dump()
        act_dict["bike_name"] = act.bike.name if act.bike else "未設定"
        act_dict["stay_count"] = stay_counts_map.get(act.id, 0)
        results.append(act_dict)

    return {
        "items": results,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page if total > 0 else 1,
    }


def get_activity_detail(session: Session, activity_id: int) -> Dict[str, Any]:
    activity = session.exec(
        select(Activity)
        .where(Activity.id == activity_id)
        .options(
            selectinload(cast(QueryableAttribute[Any], Activity.bike)),
            selectinload(cast(QueryableAttribute[Any], Activity.stay_logs))
            .selectinload(cast(QueryableAttribute[Any], StayLog.place))
            .selectinload(cast(QueryableAttribute[Any], Place.category)),
            selectinload(cast(QueryableAttribute[Any], Activity.stay_logs)).selectinload(
                cast(QueryableAttribute[Any], StayLog.images)
            ),
        )
    ).first()
    if not activity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")

    sorted_stays = sorted(activity.stay_logs, key=lambda s: (s.arrived_at, s.id or 0))
    detailed_stays = []
    for s in sorted_stays:
        place = s.place
        cat = place.category if place else None
        sorted_images = sorted(s.images, key=lambda img: img.display_order)
        s_dict = s.model_dump()
        s_dict["place_name"] = place.name if place else "不明なスポット"
        s_dict["place_address"] = (place.address or "") if place else ""
        s_dict["category_name"] = cat.name if cat else "未分類"
        s_dict["category_icon"] = (cat.icon or "map-pin") if cat else "map-pin"
        s_dict["latitude"] = place.latitude if place else None
        s_dict["longitude"] = place.longitude if place else None
        s_dict["images"] = [StayLogImageResponse.model_validate(img) for img in sorted_images]
        detailed_stays.append(s_dict)

    act_dict = activity.model_dump()
    act_dict["bike_name"] = activity.bike.name if activity.bike else "未設定"
    act_dict["stay_logs"] = detailed_stays
    act_dict["strava_url"] = f"https://www.strava.com/activities/{activity.id}"
    return act_dict


def create_activity(session: Session, act_in: ActivityCreate) -> Activity:
    existing = session.get(Activity, act_in.id)
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Activity ID already exists")

    activity = Activity.model_validate(act_in)
    session.add(activity)
    session.commit()
    session.refresh(activity)
    return activity


def update_activity(session: Session, activity_id: int, act_in: ActivityUpdate) -> Activity:
    activity = session.get(Activity, activity_id)
    if not activity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")

    act_data = act_in.model_dump(exclude_unset=True)
    for key, value in act_data.items():
        setattr(activity, key, value)
    activity.updated_at = utc_now_naive()

    session.add(activity)
    session.commit()
    session.refresh(activity)
    return activity


def delete_activity(session: Session, activity_id: int) -> None:
    activity = session.get(Activity, activity_id)
    if not activity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")

    stay_logs = session.exec(select(StayLog).where(StayLog.activity_id == activity_id)).all()
    stay_log_ids = [s.id for s in stay_logs if s.id is not None]

    image_urls_to_delete: List[str] = []
    if stay_log_ids:
        images = session.exec(select(StayLogImage).where(col(StayLogImage.stay_log_id).in_(stay_log_ids))).all()
        image_urls_to_delete = [img.image_url for img in images if img.image_url]
        for img in images:
            session.delete(img)

    for s in stay_logs:
        session.delete(s)

    activity_tags = session.exec(select(ActivityTag).where(ActivityTag.activity_id == activity_id)).all()
    for tag in activity_tags:
        session.delete(tag)

    session.delete(activity)
    session.commit()

    for img_url in image_urls_to_delete:
        delete_image_file(img_url)
