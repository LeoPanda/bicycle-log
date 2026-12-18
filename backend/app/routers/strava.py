from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.engine import Connection
from sqlmodel import Session

from app.core.auth import get_current_user
from app.core.database import get_session
from app.schemas.strava import (
    BackfillEndpointsRequest,
    BackfillEndpointsResponse,
    BackfillEnrichmentRequest,
    BackfillEnrichmentResponse,
    OAuthAuthorizeResponse,
    OAuthStatusResponse,
    StravaSyncDryRunResponse,
    StravaSyncQueuedResponse,
    StravaSyncRequest,
    SyncJobResponse,
)
from app.services.oauth_token_service import (
    build_strava_authorize_url,
    exchange_strava_oauth_code,
    get_strava_oauth_status,
)
from app.services.strava_backfill_service import (
    backfill_activity_endpoints_v23,
    run_backfill_enrichment,
)
from app.services.strava_service import has_strava_credentials
from app.services.sync_job_service import (
    create_sync_job,
    estimate_sync_dry_run,
    get_sync_job,
    resolve_sync_time_window,
    run_sync_job,
)

router = APIRouter(
    prefix="/api/strava",
    tags=["strava"],
    dependencies=[Depends(get_current_user)],
)


@router.post(
    "/sync",
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        200: {"model": StravaSyncDryRunResponse},
        202: {"model": StravaSyncQueuedResponse},
    },
)
def trigger_strava_sync(
    background_tasks: BackgroundTasks,
    req: StravaSyncRequest = Body(default_factory=StravaSyncRequest),
    session: Session = Depends(get_session),
):
    if not has_strava_credentials(session):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava API credentials are missing.",
        )

    if req.dry_run:
        dry_res = estimate_sync_dry_run(session, req)
        return JSONResponse(status_code=status.HTTP_200_OK, content=dry_res.model_dump())

    after_ts, before_ts = resolve_sync_time_window(session, req)
    job = create_sync_job(session, after_ts=after_ts, before_ts=before_ts)
    bind = session.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    background_tasks.add_task(
        run_sync_job, job.id, req.model_dump(mode="json"), engine
    )
    queued = StravaSyncQueuedResponse(job_id=job.id, status=job.status)
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content=queued.model_dump(),
    )


@router.get("/sync/{job_id}", response_model=SyncJobResponse)
def get_strava_sync_status(
    job_id: str,
    session: Session = Depends(get_session),
):
    return get_sync_job(session, job_id)


@router.post("/backfill-enrichment", response_model=BackfillEnrichmentResponse)
def trigger_backfill_enrichment(
    req: BackfillEnrichmentRequest = Body(default_factory=BackfillEnrichmentRequest),
    session: Session = Depends(get_session),
):
    return run_backfill_enrichment(session, req)


@router.post("/backfill-endpoints", response_model=BackfillEndpointsResponse)
def trigger_backfill_endpoints(
    req: BackfillEndpointsRequest = Body(default_factory=BackfillEndpointsRequest),
    session: Session = Depends(get_session),
):
    return backfill_activity_endpoints_v23(session, req)


@router.get(
    "/oauth/authorize",
    responses={
        200: {"model": OAuthAuthorizeResponse},
        302: {"description": "Redirect to Strava OAuth authorize page"},
    },
)
def strava_oauth_authorize(
    response_mode: Optional[str] = Query(
        None, description="Set to 'json' to return authorize_url as JSON instead of 302 redirect"
    ),
):
    authorize_url = build_strava_authorize_url()
    if response_mode == "json":
        return OAuthAuthorizeResponse(authorize_url=authorize_url)
    return RedirectResponse(url=authorize_url, status_code=status.HTTP_302_FOUND)


@router.get("/oauth/callback")
def strava_oauth_callback(
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    scope: Optional[str] = Query(None),
    session: Session = Depends(get_session),
):
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Strava OAuth authorization failed: {error}",
        )
    exchange_strava_oauth_code(session=session, code=code, state=state)
    return RedirectResponse(
        url="/master?tab=settings&strava_oauth=success",
        status_code=status.HTTP_302_FOUND,
    )


@router.get("/oauth/status", response_model=OAuthStatusResponse)
def strava_oauth_status(session: Session = Depends(get_session)):
    return get_strava_oauth_status(session)
