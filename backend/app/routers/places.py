from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlmodel import Session

from app.core.auth import get_current_user
from app.core.database import get_session
from app.schemas.place import (
    ApplyExclusionRadiusRequest,
    ApplyExclusionRadiusResponse,
    NearbyPlaceItem,
    OverwritePlaceRequest,
    PlaceCreate,
    PlaceListResponse,
    PlaceResponse,
    PlaceUpdate,
)
from app.schemas.tag import TagResponse, TagSyncRequest
from app.services import places_service, tag_service

router = APIRouter(prefix="/api/places", tags=["places"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=PlaceListResponse)
def list_places(
    q: Optional[str] = Query(None, description="Fuzzy search keyword"),
    category_id: Optional[int] = Query(None, description="Category filter"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    return places_service.list_places_data(
        session=session,
        q=q,
        category_id=category_id,
        page=page,
        per_page=per_page,
    )


@router.get("/search-nearby", response_model=List[NearbyPlaceItem])
def search_nearby(
    lat: float = Query(..., description="Latitude"),
    lng: Optional[float] = Query(None, description="Longitude"),
    lon: Optional[float] = Query(None, description="Longitude alias"),
    radius: Optional[float] = Query(None, gt=0, description="Radius in meters"),
    radius_m: Optional[float] = Query(None, gt=0, description="Radius in meters alias"),
    q: Optional[str] = Query(None, description="Search keyword"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of results"),
    session: Session = Depends(get_session),
):
    resolved_lng = lng if lng is not None else lon
    if resolved_lng is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Either 'lng' or 'lon' query parameter is required.",
        )
    resolved_radius = radius if radius is not None else (radius_m if radius_m is not None else 2000.0)
    return places_service.search_nearby_places(
        session=session,
        lat=lat,
        lng=resolved_lng,
        radius=resolved_radius,
        query=q,
        limit=limit,
    )


@router.post("/apply-exclusion-radius", response_model=ApplyExclusionRadiusResponse)
def apply_exclusion_radius(
    req: ApplyExclusionRadiusRequest = Body(default_factory=ApplyExclusionRadiusRequest),
    session: Session = Depends(get_session),
):
    radius_override = req.radius_meters if "radius_meters" in req.model_fields_set else None
    return places_service.apply_exclusion_radius_data(
        session=session,
        overwrite_manual=req.overwrite_manual,
        radius_meters=req.radius_meters,
        dry_run=req.dry_run,
        radius_override=radius_override,
    )


@router.post("", response_model=PlaceResponse, status_code=status.HTTP_201_CREATED)
def create_place(place_in: PlaceCreate, session: Session = Depends(get_session)):
    return places_service.create_place_data(session=session, place_in=place_in)


@router.get("/{place_id}")
def get_place(place_id: str, session: Session = Depends(get_session)):
    return places_service.get_place_detail_data(session=session, place_id=place_id)


@router.put("/{place_id}/overwrite")
def overwrite_place(
    place_id: str,
    place_in: OverwritePlaceRequest,
    session: Session = Depends(get_session),
):
    return places_service.overwrite_place_data(session=session, place_id=place_id, place_in=place_in)


@router.put("/{place_id}/tags", response_model=List[TagResponse])
def update_place_tags(
    place_id: str,
    tag_in: TagSyncRequest,
    session: Session = Depends(get_session),
):
    return tag_service.sync_place_tags(
        session=session, place_id=place_id, tag_ids=tag_in.tag_ids
    )


@router.put("/{place_id}", response_model=PlaceResponse)
def update_place(place_id: str, place_in: PlaceUpdate, session: Session = Depends(get_session)):
    return places_service.update_place_data(session=session, place_id=place_id, place_in=place_in)


@router.delete("/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_place(place_id: str, session: Session = Depends(get_session)):
    places_service.delete_place_data(session=session, place_id=place_id)
    return None
