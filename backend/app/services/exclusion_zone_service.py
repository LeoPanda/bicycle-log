import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import delete as sa_delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from app.models.category import PlaceCategory
from app.models.exclusion_zone import ExclusionZone
from app.models.place import Place
from app.models.stay_log import StayLog
from app.models.tag import PlaceTag
from app.schemas.exclusion_zone import ExclusionZoneCreate, ExclusionZoneUpdate
from app.services.exclusion_zone_apply_service import (
    apply_exclusion_zones_data,  # noqa: F401 - re-exported
    count_place_stay_logs,
    now_utc_naive,
)
from app.services.stop_detection import haversine_distance

_DEFAULT_ADDRESS_PREFIX = "除外拠点: "


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _resolve_anchor_category_id(session: Session) -> Optional[int]:
    category = session.exec(
        select(PlaceCategory).where(PlaceCategory.name == "未分類")
    ).first()
    if not category:
        category = session.exec(
            select(PlaceCategory).where(PlaceCategory.name == "その他")
        ).first()
    return category.id if category else None


def _generate_anchor_place_id(session: Session) -> str:
    for _ in range(5):
        candidate = f"zone_anchor_{uuid.uuid4().hex[:12]}"
        if session.get(Place, candidate) is None:
            return candidate
    return f"zone_anchor_{uuid.uuid4().hex[:12]}"


def _zone_to_dict(zone: ExclusionZone, stay_log_count: int) -> Dict[str, Any]:
    return {
        "id": zone.id,
        "name": zone.name,
        "latitude": zone.latitude,
        "longitude": zone.longitude,
        "radius_meters": zone.radius_meters,
        "anchor_place_id": zone.anchor_place_id,
        "stay_log_count": stay_log_count,
        "created_at": zone.created_at,
        "updated_at": zone.updated_at,
    }


def list_exclusion_zones(session: Session) -> List[Dict[str, Any]]:
    zones = list(
        session.exec(select(ExclusionZone).order_by(col(ExclusionZone.id).asc())).all()
    )
    if not zones:
        return []
    counts_map = count_place_stay_logs(
        session, [z.anchor_place_id for z in zones]
    )
    return [
        _zone_to_dict(zone, counts_map.get(zone.anchor_place_id, 0))
        for zone in zones
    ]


def create_exclusion_zone(
    session: Session, zone_in: ExclusionZoneCreate
) -> Dict[str, Any]:
    existing = session.exec(
        select(ExclusionZone).where(ExclusionZone.name == zone_in.name)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Exclusion zone '{zone_in.name}' already exists.",
        )

    anchor_place_id = _generate_anchor_place_id(session)
    category_id = _resolve_anchor_category_id(session)
    now_naive = now_utc_naive()
    now_utc = _now_utc()

    anchor_place = Place(
        id=anchor_place_id,
        name=zone_in.name,
        category_id=category_id,
        address=f"{_DEFAULT_ADDRESS_PREFIX}{zone_in.name}",
        latitude=zone_in.latitude,
        longitude=zone_in.longitude,
        exclude_from_analytics=True,
        exclusion_locked=True,
        created_at=now_naive,
        updated_at=now_naive,
    )
    session.add(anchor_place)
    session.flush()

    zone = ExclusionZone(
        name=zone_in.name,
        latitude=zone_in.latitude,
        longitude=zone_in.longitude,
        radius_meters=zone_in.radius_meters,
        anchor_place_id=anchor_place_id,
        created_at=now_utc,
        updated_at=now_utc,
    )
    session.add(zone)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Exclusion zone '{zone_in.name}' already exists.",
        )

    session.refresh(zone)
    return _zone_to_dict(zone, 0)


def update_exclusion_zone(
    session: Session, zone_id: int, zone_in: ExclusionZoneUpdate
) -> Dict[str, Any]:
    zone = session.get(ExclusionZone, zone_id)
    if not zone:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Exclusion zone not found.",
        )

    update_data = zone_in.model_dump(exclude_unset=True)
    if "name" in update_data and update_data["name"] != zone.name:
        duplicate = session.exec(
            select(ExclusionZone).where(
                ExclusionZone.name == update_data["name"],
                ExclusionZone.id != zone_id,
            )
        ).first()
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Exclusion zone '{update_data['name']}' already exists.",
            )

    old_name = zone.name
    for key, value in update_data.items():
        setattr(zone, key, value)
    zone.updated_at = _now_utc()

    anchor_place = session.get(Place, zone.anchor_place_id)
    if anchor_place is None:
        now_naive = now_utc_naive()
        anchor_place = Place(
            id=zone.anchor_place_id,
            name=zone.name,
            category_id=_resolve_anchor_category_id(session),
            address=f"{_DEFAULT_ADDRESS_PREFIX}{zone.name}",
            latitude=zone.latitude,
            longitude=zone.longitude,
            exclude_from_analytics=True,
            exclusion_locked=True,
            created_at=now_naive,
            updated_at=now_naive,
        )
        session.add(anchor_place)
    elif any(field in update_data for field in ("name", "latitude", "longitude")):
        if "name" in update_data:
            if (
                anchor_place.address is None
                or anchor_place.address == f"{_DEFAULT_ADDRESS_PREFIX}{old_name}"
            ):
                anchor_place.address = f"{_DEFAULT_ADDRESS_PREFIX}{zone.name}"
            anchor_place.name = zone.name
        if "latitude" in update_data:
            anchor_place.latitude = zone.latitude
        if "longitude" in update_data:
            anchor_place.longitude = zone.longitude
        anchor_place.exclude_from_analytics = True
        anchor_place.exclusion_locked = True
        anchor_place.updated_at = now_utc_naive()
        session.add(anchor_place)

    session.add(zone)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Exclusion zone name conflicts with an existing zone.",
        )

    session.refresh(zone)
    counts_map = count_place_stay_logs(session, [zone.anchor_place_id])
    return _zone_to_dict(zone, counts_map.get(zone.anchor_place_id, 0))


def delete_exclusion_zone(session: Session, zone_id: int) -> Dict[str, Any]:
    zone = session.get(ExclusionZone, zone_id)
    if not zone:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Exclusion zone not found.",
        )

    anchor_place_id = zone.anchor_place_id
    deleted_zone_id = int(zone.id) if zone.id is not None else zone_id
    stay_count = int(
        session.exec(
            select(func.count(col(StayLog.id))).where(
                StayLog.place_id == anchor_place_id
            )
        ).one()
        or 0
    )

    session.delete(zone)
    session.flush()

    anchor_place_deleted = False
    anchor_place = session.get(Place, anchor_place_id)
    if stay_count == 0 and anchor_place is not None:
        session.execute(
            sa_delete(PlaceTag).where(col(PlaceTag.place_id) == anchor_place_id)
        )
        session.delete(anchor_place)
        anchor_place_deleted = True
    elif anchor_place is not None:
        anchor_place.exclude_from_analytics = True
        anchor_place.updated_at = now_utc_naive()
        session.add(anchor_place)

    session.commit()
    return {
        "status": "deleted",
        "id": deleted_zone_id,
        "anchor_place_deleted": anchor_place_deleted,
    }


def find_matching_exclusion_zone_anchor(
    session: Session, lat: float, lng: float
) -> Optional[Place]:
    """Return the closest matching zone's anchor Place if (lat, lng) is within radius."""
    zones = list(
        session.exec(select(ExclusionZone).order_by(col(ExclusionZone.id).asc())).all()
    )
    if not zones:
        return None

    best_zone: Optional[ExclusionZone] = None
    best_dist = float("inf")
    for zone in zones:
        dist = haversine_distance(lat, lng, zone.latitude, zone.longitude)
        if dist <= zone.radius_meters and dist < best_dist:
            best_dist = dist
            best_zone = zone

    if best_zone is None:
        return None
    return session.get(Place, best_zone.anchor_place_id)
