from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session

from app.core.auth import get_current_user
from app.core.database import get_session
from app.schemas.activity import (
    ActivityCreate,
    ActivityDetailResponse,
    ActivityListResponse,
    ActivityResponse,
    ActivityUpdate,
    ActivityWeatherResponse,
    ElevationProfileResponse,
)
from app.schemas.tag import TagResponse, TagSyncRequest
from app.services import activity_enrichment_service, activity_service, tag_service
from app.services.elevation_service import fetch_and_save_elevation_profile
from app.services.strava_client import StravaRateLimitError
from app.services.weather_service import fetch_and_save_weather

router = APIRouter(
    prefix="/api/activities",
    tags=["activities"],
    dependencies=[Depends(get_current_user)],
)


@router.get("", response_model=ActivityListResponse)
def list_activities(
    q: Optional[str] = Query(None, description="Fuzzy search keyword"),
    bike_id: Optional[int] = Query(None, description="Bike filter"),
    tag_id: Optional[int] = Query(None, description="Tag filter"),
    sort_by: str = Query(
        "start_date",
        description="Sort column: start_date, distance, total_elevation_gain, stay_count",
    ),
    sort_order: str = Query("desc", description="Sort order: asc or desc"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    return activity_enrichment_service.list_activities_with_tag_support(
        session=session,
        q=q,
        bike_id=bike_id,
        tag_id=tag_id,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        per_page=per_page,
    )


@router.post("", response_model=ActivityResponse, status_code=status.HTTP_201_CREATED)
def create_activity(act_in: ActivityCreate, session: Session = Depends(get_session)):
    normalized = activity_enrichment_service.normalize_activity_create_utc(act_in)
    return activity_service.create_activity(session=session, act_in=normalized)


@router.get("/{activity_id}", response_model=ActivityDetailResponse)
def get_activity(activity_id: int, session: Session = Depends(get_session)):
    detail = activity_service.get_activity_detail(session=session, activity_id=activity_id)
    return activity_enrichment_service.enrich_activity_detail(
        session=session, detail=detail, activity_id=activity_id
    )


@router.put("/{activity_id}", response_model=ActivityResponse)
def update_activity(
    activity_id: int,
    act_in: ActivityUpdate,
    session: Session = Depends(get_session),
):
    normalized = activity_enrichment_service.normalize_activity_update_utc(act_in)
    return activity_service.update_activity(
        session=session, activity_id=activity_id, act_in=normalized
    )


@router.put("/{activity_id}/tags", response_model=List[TagResponse])
def update_activity_tags(
    activity_id: int,
    tag_in: TagSyncRequest,
    session: Session = Depends(get_session),
):
    return tag_service.sync_activity_tags(
        session=session, activity_id=activity_id, tag_ids=tag_in.tag_ids
    )


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_activity(activity_id: int, session: Session = Depends(get_session)):
    activity_service.delete_activity(session=session, activity_id=activity_id)
    return None


@router.post("/{activity_id}/elevation-profile/fetch", response_model=ElevationProfileResponse)
def fetch_activity_elevation_profile(
    activity_id: int,
    force: bool = Query(False, description="Force re-fetch from Strava Streams"),
    session: Session = Depends(get_session),
):
    try:
        return fetch_and_save_elevation_profile(
            session=session, activity_id=activity_id, force=force
        )
    except StravaRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        )


@router.post("/{activity_id}/weather/fetch", response_model=ActivityWeatherResponse)
def fetch_activity_weather(
    activity_id: int,
    force: bool = Query(False, description="Force re-fetch from Open-Meteo"),
    session: Session = Depends(get_session),
):
    return fetch_and_save_weather(
        session=session, activity_id=activity_id, force=force
    )
