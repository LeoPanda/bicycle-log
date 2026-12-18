from typing import List

from fastapi import APIRouter, Body, Depends, status
from sqlmodel import Session

from app.core.auth import get_current_user
from app.core.database import get_session
from app.schemas.exclusion_zone import (
    ApplyExclusionZonesRequest,
    ApplyExclusionZonesResponse,
    ExclusionZoneCreate,
    ExclusionZoneDeleteResponse,
    ExclusionZoneResponse,
    ExclusionZoneUpdate,
)
from app.services import exclusion_zone_service

router = APIRouter(
    prefix="/api/exclusion-zones",
    tags=["exclusion-zones"],
    dependencies=[Depends(get_current_user)],
)


@router.get("", response_model=List[ExclusionZoneResponse])
def list_exclusion_zones(session: Session = Depends(get_session)):
    return exclusion_zone_service.list_exclusion_zones(session=session)


@router.post("", response_model=ExclusionZoneResponse, status_code=status.HTTP_201_CREATED)
def create_exclusion_zone(
    zone_in: ExclusionZoneCreate,
    session: Session = Depends(get_session),
):
    return exclusion_zone_service.create_exclusion_zone(session=session, zone_in=zone_in)


@router.post("/apply", response_model=ApplyExclusionZonesResponse)
def apply_exclusion_zones(
    req: ApplyExclusionZonesRequest = Body(default_factory=ApplyExclusionZonesRequest),
    session: Session = Depends(get_session),
):
    return exclusion_zone_service.apply_exclusion_zones_data(
        session=session,
        dry_run=req.dry_run,
        overwrite_manual=req.overwrite_manual,
        delete_merged_places=req.delete_merged_places,
    )


@router.put("/{zone_id}", response_model=ExclusionZoneResponse)
def update_exclusion_zone(
    zone_id: int,
    zone_in: ExclusionZoneUpdate,
    session: Session = Depends(get_session),
):
    return exclusion_zone_service.update_exclusion_zone(
        session=session, zone_id=zone_id, zone_in=zone_in
    )


@router.delete("/{zone_id}", response_model=ExclusionZoneDeleteResponse)
def delete_exclusion_zone(
    zone_id: int,
    session: Session = Depends(get_session),
):
    return exclusion_zone_service.delete_exclusion_zone(session=session, zone_id=zone_id)
