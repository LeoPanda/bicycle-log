import logging
import uuid
from typing import Any, Dict, List, Optional, cast

from fastapi import HTTPException, status
from sqlalchemy.orm import QueryableAttribute, selectinload
from sqlmodel import Session, col, func, or_, select

from app.core.datetime_utils import to_jst_datetime, utc_now_naive
from app.models.category import PlaceCategory
from app.models.place import Place
from app.models.stay_log import StayLog
from app.models.tag import PlaceTag, Tag
from app.schemas.place import OverwritePlaceRequest, PlaceCreate, PlaceResponse, PlaceUpdate
from app.schemas.stay_log import StayLogImageResponse
from app.schemas.tag import TagResponse
from app.services.exclusion_zone_service import find_matching_exclusion_zone_anchor
from app.services.google_places_client import (
    fetch_nearby_place_from_google,
    search_google_places_api,
)
from app.services.place_exclusion_service import (
    BASE_EXCLUSION_PLACE_NAMES,  # noqa: F401 - re-exported
    DEFAULT_EXCLUSION_RADIUS_METERS,  # noqa: F401 - re-exported
    apply_exclusion_radius_data,  # noqa: F401 - re-exported
    compute_bbox,
    should_exclude_place_by_proximity,
)
from app.services.stop_detection import haversine_distance

logger = logging.getLogger("app.services.places")


def get_or_create_place_for_stop(
    session: Session,
    lat: float,
    lng: float,
    search_radius_meters: float = 50.0,
) -> Place:
    anchor_place = find_matching_exclusion_zone_anchor(session, lat, lng)
    if anchor_place is not None:
        logger.info(
            f"Exclusion zone anchor hit: {anchor_place.name} ({anchor_place.id})"
        )
        return anchor_place

    min_lat, max_lat, min_lng, max_lng = compute_bbox(lat, lng, search_radius_meters)
    bbox_places = session.exec(
        select(Place).where(
            Place.latitude >= min_lat,
            Place.latitude <= max_lat,
            Place.longitude >= min_lng,
            Place.longitude <= max_lng,
        )
    ).all()
    closest_place: Optional[Place] = None
    closest_dist = float("inf")
    for place in bbox_places:
        dist = haversine_distance(lat, lng, place.latitude, place.longitude)
        if dist <= search_radius_meters and dist < closest_dist:
            closest_place = place
            closest_dist = dist
    if closest_place is not None:
        logger.info(
            f"Primary cache hit for spot within {closest_dist:.1f}m: "
            f"{closest_place.name} ({closest_place.id})"
        )
        return closest_place

    place_name = "未分類の滞在スポット"
    address = f"緯度: {lat:.4f}, 経度: {lng:.4f}"
    place_id = f"place_{uuid.uuid4().hex[:12]}"
    category_name = "未分類"

    google_res = fetch_nearby_place_from_google(lat, lng, search_radius_meters, session=session)
    if google_res:
        p_id, p_name, p_addr, c_name = google_res
        place_id = p_id or place_id
        place_name = p_name or place_name
        address = p_addr or address
        category_name = c_name or category_name
        logger.info(f"Google Places API hit: {place_name} ({place_id}) - {category_name}")

    existing_place = session.get(Place, place_id)
    if existing_place:
        return existing_place

    category = session.exec(select(PlaceCategory).where(PlaceCategory.name == category_name)).first()
    if not category:
        category = session.exec(select(PlaceCategory).where(PlaceCategory.name == "その他")).first()
    if not category:
        category = session.exec(select(PlaceCategory).where(PlaceCategory.name == "未分類")).first()

    exclude_flag = should_exclude_place_by_proximity(session, place_name, lat, lng)
    new_place = Place(
        id=place_id,
        name=place_name,
        category_id=category.id if category else None,
        address=address,
        latitude=lat,
        longitude=lng,
        exclude_from_analytics=exclude_flag,
    )
    session.add(new_place)
    session.commit()
    session.refresh(new_place)
    return new_place


def search_nearby_places(
    session: Session,
    lat: float,
    lng: float,
    radius: float = 2000.0,
    query: Optional[str] = None,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    google_results = search_google_places_api(lat, lng, radius, query)
    for item in google_results:
        item["distance_m"] = round(
            haversine_distance(lat, lng, float(item["latitude"]), float(item["longitude"])), 1
        )

    min_lat, max_lat, min_lng, max_lng = compute_bbox(lat, lng, radius)
    stmt = (
        select(Place)
        .options(selectinload(cast(QueryableAttribute[Any], Place.category)))
        .where(
            Place.latitude >= min_lat,
            Place.latitude <= max_lat,
            Place.longitude >= min_lng,
            Place.longitude <= max_lng,
        )
    )
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                col(Place.name).like(pattern),
                col(Place.address).like(pattern),
            )
        )

    db_places = session.exec(stmt).all()
    db_results: List[Dict[str, Any]] = []
    for p in db_places:
        dist = haversine_distance(lat, lng, p.latitude, p.longitude)
        if dist <= radius:
            db_results.append({
                "id": p.id,
                "name": p.name,
                "address": p.address or "",
                "latitude": p.latitude,
                "longitude": p.longitude,
                "category_name": p.category.name if p.category else "未分類",
                "source": "local_db",
                "distance_m": round(dist, 1),
            })

    seen_ids = set()
    combined: List[Dict[str, Any]] = []
    for item in db_results + google_results:
        item_id = item.get("id")
        if item_id and item_id not in seen_ids:
            seen_ids.add(item_id)
            combined.append(item)

    combined.sort(key=lambda x: float(x.get("distance_m", float("inf"))))
    return combined[:limit]


def list_places_data(
    session: Session,
    q: Optional[str] = None,
    category_id: Optional[int] = None,
    page: int = 1,
    per_page: int = 20,
) -> Dict[str, Any]:
    statement = (
        select(Place, func.count(col(StayLog.id)).label("visit_count"))
        .outerjoin(StayLog, col(Place.id) == col(StayLog.place_id))
    )
    if category_id is not None:
        statement = statement.where(Place.category_id == category_id)
    if q:
        search_pattern = f"%{q}%"
        statement = statement.where(
            or_(
                col(Place.name).like(search_pattern),
                col(Place.address).like(search_pattern),
            )
        )
    statement = statement.group_by(Place.id)
    total = int(session.exec(select(func.count()).select_from(statement.subquery())).one() or 0)

    offset = (page - 1) * per_page
    rows = session.exec(
        statement.order_by(func.count(col(StayLog.id)).desc(), col(Place.name).asc())
        .offset(offset)
        .limit(per_page)
    ).all()

    cat_ids = {p.category_id for p, _ in rows if p.category_id is not None}
    cats_map: Dict[int, PlaceCategory] = {}
    if cat_ids:
        cats = session.exec(select(PlaceCategory).where(col(PlaceCategory.id).in_(cat_ids))).all()
        cats_map = {c.id: c for c in cats if c.id is not None}

    results = []
    for p, stay_count in rows:
        cat = cats_map.get(p.category_id) if p.category_id is not None else None
        p_dict = p.model_dump()
        p_dict["category_name"] = cat.name if cat else "未分類"
        p_dict["category_icon"] = cat.icon if cat else "map-pin"
        p_dict["visit_count"] = stay_count
        results.append(p_dict)

    return {
        "items": results,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page if total > 0 else 1,
    }


def get_place_detail_data(session: Session, place_id: str) -> Dict[str, Any]:
    place = session.exec(
        select(Place)
        .options(selectinload(cast(QueryableAttribute[Any], Place.category)))
        .where(Place.id == place_id)
    ).first()
    if not place:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Place not found")

    stay_logs = session.exec(
        select(StayLog)
        .options(
            selectinload(cast(QueryableAttribute[Any], StayLog.activity)),
            selectinload(cast(QueryableAttribute[Any], StayLog.images)),
        )
        .where(StayLog.place_id == place_id)
        .order_by(col(StayLog.arrived_at).desc())
    ).all()

    detailed_stays = []
    for s in stay_logs:
        sorted_images = sorted(s.images, key=lambda img: img.display_order)
        s_dict = s.model_dump()
        for dt_field in ("arrived_at", "left_at", "created_at", "updated_at"):
            s_dict[dt_field] = to_jst_datetime(s_dict[dt_field])
        s_dict["activity_name"] = s.activity.name if s.activity else f"アクティビティ #{s.activity_id}"
        s_dict["activity_start_date"] = (
            to_jst_datetime(s.activity.start_date).isoformat()
            if (s.activity and s.activity.start_date)
            else None
        )
        s_dict["images"] = [StayLogImageResponse.model_validate(img) for img in sorted_images]
        detailed_stays.append(s_dict)

    tags = session.exec(
        select(Tag)
        .join(PlaceTag, col(Tag.id) == col(PlaceTag.tag_id))
        .where(PlaceTag.place_id == place_id)
        .order_by(col(Tag.name).asc())
    ).all()

    p_dict = PlaceResponse.model_validate(place).model_dump()
    p_dict["category_name"] = place.category.name if place.category else "未分類"
    p_dict["category_icon"] = place.category.icon if place.category else "map-pin"
    p_dict["visit_count"] = len(stay_logs)
    p_dict["stay_logs"] = detailed_stays
    p_dict["tags"] = [TagResponse.model_validate(t) for t in tags]
    return p_dict


def create_place_data(session: Session, place_in: PlaceCreate) -> Place:
    existing = session.get(Place, place_in.id)
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Place ID already exists")
    place_payload = place_in.model_dump()
    if place_in.exclude_from_analytics is None:
        place_payload["exclude_from_analytics"] = should_exclude_place_by_proximity(
            session, place_in.name, place_in.latitude, place_in.longitude
        )
    place = Place.model_validate(place_payload)
    session.add(place)
    session.commit()
    session.refresh(place)
    return place


def update_place_data(session: Session, place_id: str, place_in: PlaceUpdate) -> Place:
    place = session.get(Place, place_id)
    if not place:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Place not found")

    place_data = place_in.model_dump(exclude_unset=True)
    if (
        "exclude_from_analytics" in place_data
        and place_data["exclude_from_analytics"] is not None
        and place_data["exclude_from_analytics"] != place.exclude_from_analytics
        and "exclusion_locked" not in place_data
    ):
        place.exclusion_locked = True

    for key, value in place_data.items():
        setattr(place, key, value)
    place.updated_at = utc_now_naive()
    session.add(place)
    session.commit()
    session.refresh(place)
    return place


def delete_place_data(session: Session, place_id: str) -> None:
    place = session.get(Place, place_id)
    if not place:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Place not found")
    session.delete(place)
    session.commit()


def overwrite_place_data(session: Session, place_id: str, place_in: OverwritePlaceRequest) -> Dict[str, Any]:
    current_place = session.get(Place, place_id)
    if not current_place:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Current place not found")

    cat_name = place_in.category_name or "未分類"
    category = session.exec(select(PlaceCategory).where(PlaceCategory.name == cat_name)).first()
    if not category:
        category = session.exec(select(PlaceCategory).where(PlaceCategory.name == "未分類")).first()

    target_place_id = place_in.new_place_id
    if target_place_id == place_id:
        current_place.name = place_in.name
        current_place.address = place_in.address
        current_place.latitude = place_in.latitude
        current_place.longitude = place_in.longitude
        if category:
            current_place.category_id = category.id
        current_place.updated_at = utc_now_naive()
        session.add(current_place)
        session.commit()
        session.refresh(current_place)
        target_place = current_place
    else:
        existing_target = session.get(Place, target_place_id)
        if not existing_target:
            exclude_flag = should_exclude_place_by_proximity(
                session, place_in.name, place_in.latitude, place_in.longitude
            )
            target_place = Place(
                id=target_place_id,
                name=place_in.name,
                address=place_in.address,
                latitude=place_in.latitude,
                longitude=place_in.longitude,
                category_id=category.id if category else None,
                exclude_from_analytics=exclude_flag,
            )
            session.add(target_place)
        else:
            target_place = existing_target
            target_place.name = place_in.name
            target_place.address = place_in.address
            target_place.latitude = place_in.latitude
            target_place.longitude = place_in.longitude
            if category:
                target_place.category_id = category.id
            target_place.updated_at = utc_now_naive()
            session.add(target_place)
        session.commit()
        session.refresh(target_place)

        stay_logs = session.exec(select(StayLog).where(StayLog.place_id == place_id)).all()
        for stay in stay_logs:
            stay.place_id = target_place_id
            stay.updated_at = utc_now_naive()
            session.add(stay)
        session.commit()

        current_place.stay_logs = []
        session.delete(current_place)
        session.commit()

    return get_place_detail_data(session, target_place.id)
