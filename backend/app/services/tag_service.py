from typing import Any, List, Type, Union, cast

from fastapi import HTTPException, status
from sqlmodel import Session, col, select

from app.models.activity import Activity
from app.models.place import Place
from app.models.tag import ActivityTag, PlaceTag, Tag
from app.schemas.tag import TagCreate


def list_tags(session: Session) -> List[Tag]:
    return list(session.exec(select(Tag).order_by(col(Tag.name).asc())).all())


def create_tag(session: Session, tag_in: TagCreate) -> Tag:
    existing = session.exec(select(Tag).where(Tag.name == tag_in.name)).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tag already exists")

    tag = Tag.model_validate(tag_in)
    session.add(tag)
    session.commit()
    session.refresh(tag)
    return tag


def delete_tag(session: Session, tag_id: int) -> None:
    tag = session.get(Tag, tag_id)
    if not tag:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tag not found")
    session.delete(tag)
    session.commit()


def _sync_entity_tags(
    session: Session,
    link_model: Union[Type[ActivityTag], Type[PlaceTag]],
    fk_field: str,
    target_id: Any,
    tag_ids: List[int],
) -> List[Tag]:
    """Validate tag_ids, diff-sync link rows atomically, and return sorted Tag rows."""
    unique_tag_ids = list(dict.fromkeys(tag_ids))
    if unique_tag_ids:
        found_ids = set(
            session.exec(select(Tag.id).where(col(Tag.id).in_(unique_tag_ids))).all()
        )
        missing_ids = [tid for tid in unique_tag_ids if tid not in found_ids]
        if missing_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tag not found: {missing_ids}",
            )

    fk_col = getattr(link_model, fk_field)
    existing_links = cast(
        List[Union[ActivityTag, PlaceTag]],
        session.exec(select(link_model).where(fk_col == target_id)).all(),
    )
    target_tag_set = set(unique_tag_ids)
    existing_tag_set = {link.tag_id for link in existing_links}

    for link in existing_links:
        if link.tag_id not in target_tag_set:
            session.delete(link)

    for tid in unique_tag_ids:
        if tid not in existing_tag_set:
            session.add(link_model(**{fk_field: target_id, "tag_id": tid}))

    session.commit()
    if not unique_tag_ids:
        return []
    return list(
        session.exec(
            select(Tag).where(col(Tag.id).in_(unique_tag_ids)).order_by(col(Tag.name).asc())
        ).all()
    )


def sync_activity_tags(session: Session, activity_id: int, tag_ids: List[int]) -> List[Tag]:
    """Replace tags linked to an activity and return the updated tag list."""
    if not session.get(Activity, activity_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")
    return _sync_entity_tags(
        session=session,
        link_model=ActivityTag,
        fk_field="activity_id",
        target_id=activity_id,
        tag_ids=tag_ids,
    )


def sync_place_tags(session: Session, place_id: str, tag_ids: List[int]) -> List[Tag]:
    """Replace tags linked to a place and return the updated tag list."""
    if not session.get(Place, place_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Place not found")
    return _sync_entity_tags(
        session=session,
        link_model=PlaceTag,
        fk_field="place_id",
        target_id=place_id,
        tag_ids=tag_ids,
    )
