from typing import Any, Dict, List, Optional, cast

from fastapi import HTTPException, status
from sqlalchemy.orm import QueryableAttribute, selectinload
from sqlmodel import Session, col, select

from app.core.datetime_utils import to_jst_datetime, to_utc_naive, utc_now_naive
from app.models.category import PlaceCategory
from app.models.place import Place
from app.models.stay_log import StayLog, StayLogImage
from app.schemas.place import PlaceResponse
from app.schemas.stay_log import (
    StayLogCreate,
    StayLogImageResponse,
    StayLogImageUpdate,
    StayLogUpdate,
    UpdateStayLogPlaceRequest,
)
from app.services.image_service import delete_image_file
from app.services.places_service import should_exclude_place_by_proximity


def _dump_stay_log_jst(stay: StayLog) -> Dict[str, Any]:
    s_dict = stay.model_dump()
    for field in ("arrived_at", "left_at", "created_at", "updated_at"):
        s_dict[field] = to_jst_datetime(s_dict[field])
    return s_dict


def ensure_stay_log_exists(session: Session, stay_id: int) -> StayLog:
    stay = session.get(StayLog, stay_id)
    if not stay:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stay log not found")
    return stay


def list_stay_logs(session: Session) -> List[Dict[str, Any]]:
    stay_logs = session.exec(
        select(StayLog)
        .options(
            selectinload(cast(QueryableAttribute[Any], StayLog.place)),
            selectinload(cast(QueryableAttribute[Any], StayLog.activity)),
            selectinload(cast(QueryableAttribute[Any], StayLog.images)),
        )
        .order_by(col(StayLog.arrived_at).desc())
    ).all()
    results = []
    for s in stay_logs:
        sorted_images = sorted(s.images, key=lambda img: img.display_order)
        s_dict = _dump_stay_log_jst(s)
        s_dict["place_name"] = s.place.name if s.place else ""
        s_dict["activity_name"] = s.activity.name if s.activity else ""
        s_dict["images"] = [StayLogImageResponse.model_validate(img) for img in sorted_images]
        results.append(s_dict)
    return results


def get_stay_log(session: Session, stay_id: int) -> Dict[str, Any]:
    stay = session.exec(
        select(StayLog)
        .options(
            selectinload(cast(QueryableAttribute[Any], StayLog.place)),
            selectinload(cast(QueryableAttribute[Any], StayLog.activity)),
            selectinload(cast(QueryableAttribute[Any], StayLog.images)),
        )
        .where(StayLog.id == stay_id)
    ).first()
    if not stay:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stay log not found")

    sorted_images = sorted(stay.images, key=lambda img: img.display_order)
    s_dict = _dump_stay_log_jst(stay)
    s_dict["place_name"] = stay.place.name if stay.place else ""
    s_dict["place"] = PlaceResponse.model_validate(stay.place) if stay.place else None
    s_dict["activity_name"] = stay.activity.name if stay.activity else ""
    s_dict["images"] = [StayLogImageResponse.model_validate(img) for img in sorted_images]
    return s_dict


def create_stay_log(session: Session, stay_in: StayLogCreate) -> StayLog:
    normalized = stay_in.model_copy(
        update={
            "arrived_at": to_utc_naive(stay_in.arrived_at),
            "left_at": to_utc_naive(stay_in.left_at),
        }
    )
    stay_log = StayLog.model_validate(normalized)
    session.add(stay_log)
    session.commit()
    session.refresh(stay_log)
    return stay_log


def update_stay_log(session: Session, stay_id: int, stay_in: StayLogUpdate) -> StayLog:
    stay = ensure_stay_log_exists(session, stay_id)
    stay_data = stay_in.model_dump(exclude_unset=True)
    for key, value in stay_data.items():
        setattr(stay, key, value)
    stay.updated_at = utc_now_naive()

    session.add(stay)
    session.commit()
    session.refresh(stay)
    return stay


def update_stay_log_place(session: Session, stay_id: int, place_in: UpdateStayLogPlaceRequest) -> Dict[str, Any]:
    stay = ensure_stay_log_exists(session, stay_id)

    cat_name = place_in.category_name or "未分類"
    category = session.exec(select(PlaceCategory).where(PlaceCategory.name == cat_name)).first()
    if not category:
        category = session.exec(select(PlaceCategory).where(PlaceCategory.name == "未分類")).first()

    place = session.get(Place, place_in.place_id)
    if not place:
        exclude_flag = should_exclude_place_by_proximity(
            session, place_in.name, place_in.latitude, place_in.longitude
        )
        place = Place(
            id=place_in.place_id,
            name=place_in.name,
            address=place_in.address,
            latitude=place_in.latitude,
            longitude=place_in.longitude,
            category_id=category.id if category else None,
            exclude_from_analytics=exclude_flag,
        )
        session.add(place)
    else:
        place.name = place_in.name
        place.address = place_in.address
        place.latitude = place_in.latitude
        place.longitude = place_in.longitude
        if category:
            place.category_id = category.id
        place.updated_at = utc_now_naive()
        session.add(place)

    session.commit()
    session.refresh(place)

    stay.place_id = place.id
    stay.updated_at = utc_now_naive()
    session.add(stay)
    session.commit()
    session.refresh(stay)

    images = session.exec(
        select(StayLogImage)
        .where(StayLogImage.stay_log_id == stay_id)
        .order_by(col(StayLogImage.display_order).asc())
    ).all()
    s_dict = _dump_stay_log_jst(stay)
    s_dict["place_name"] = place.name
    s_dict["place_address"] = place.address or ""
    s_dict["latitude"] = place.latitude
    s_dict["longitude"] = place.longitude
    s_dict["place"] = PlaceResponse.model_validate(place)
    s_dict["images"] = [StayLogImageResponse.model_validate(img) for img in images]
    return s_dict


def add_image_to_stay_log(
    session: Session,
    stay_id: int,
    image_url: str,
    comment: Optional[str] = None,
) -> StayLogImage:
    ensure_stay_log_exists(session, stay_id)

    existing_images = session.exec(select(StayLogImage).where(StayLogImage.stay_log_id == stay_id)).all()
    max_order = max([img.display_order for img in existing_images], default=0)

    image_rec = StayLogImage(
        stay_log_id=stay_id,
        image_url=image_url,
        comment=comment,
        display_order=max_order + 1,
    )
    session.add(image_rec)
    session.commit()
    session.refresh(image_rec)
    return image_rec


def update_stay_log_image(session: Session, image_id: int, image_in: StayLogImageUpdate) -> StayLogImage:
    img = session.get(StayLogImage, image_id)
    if not img:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    img.comment = image_in.comment
    img.updated_at = utc_now_naive()
    session.add(img)
    session.commit()
    session.refresh(img)
    return img


def delete_stay_log_image(session: Session, image_id: int) -> None:
    img = session.get(StayLogImage, image_id)
    if not img:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    image_url = img.image_url
    session.delete(img)
    session.commit()
    delete_image_file(image_url)
