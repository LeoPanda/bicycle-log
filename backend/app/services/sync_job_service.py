import logging
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, Optional, Set, Tuple
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, status
from sqlalchemy.engine import Engine
from sqlmodel import Session, col, select

from app.models.activity import Activity
from app.models.sync_job import SyncJob
from app.schemas.activity import to_aware_utc
from app.schemas.strava import StravaSyncDryRunResponse, StravaSyncRequest
from app.services.strava_client import (
    StravaRateLimitError,
    fetch_athlete_activities,
    get_strava_access_token,
)
from app.services.strava_service import (
    execute_sync_job,
    has_strava_credentials,
    select_candidate_activities,
)

logger = logging.getLogger("app.services.sync_job")
JST = ZoneInfo("Asia/Tokyo")


def resolve_sync_time_window(
    session: Session,
    req: StravaSyncRequest,
) -> Tuple[int, Optional[int]]:
    """Compute Strava API (after_ts, before_ts) UNIX timestamps from request options."""
    if req.mode == "all":
        return 0, None

    if req.mode == "days":
        days = req.days or 7
        after_ts = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
        return max(0, after_ts), None

    if req.mode == "range":
        after_ts = 0
        before_ts: Optional[int] = None
        if req.after_date:
            dt_after = datetime.combine(req.after_date, time.min, tzinfo=JST)
            after_ts = max(0, int(dt_after.timestamp()))
        if req.before_date:
            dt_before = datetime.combine(req.before_date, time.max, tzinfo=JST)
            before_ts = int(dt_before.timestamp())
        return after_ts, before_ts

    latest_activity = session.exec(
        select(Activity).order_by(col(Activity.start_date).desc())
    ).first()
    if latest_activity:
        dt_utc = to_aware_utc(latest_activity.start_date)
        return max(0, int(dt_utc.timestamp()) + 1), None
    return 0, None


def estimate_sync_dry_run(
    session: Session,
    req: StravaSyncRequest,
) -> StravaSyncDryRunResponse:
    """Fetch activity index without mutations and estimate Strava/Meteo request count."""
    if not has_strava_credentials(session):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava API credentials are missing.",
        )

    after_ts, before_ts = resolve_sync_time_window(session, req)
    existing_ids: Set[int] = (
        set(session.exec(select(Activity.id)).all()) if req.skip_existing else set()
    )

    try:
        with httpx.Client(timeout=30.0) as client:
            access_token = get_strava_access_token(client, session=session)
            raw_activities = fetch_athlete_activities(
                client,
                access_token,
                after_timestamp=after_ts,
                before_timestamp=before_ts,
                existing_ids=existing_ids if req.skip_existing else None,
                max_new_rides=req.max_activities,
            )
    except StravaRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        )

    candidates = select_candidate_activities(
        session, raw_activities, req.skip_existing, req.max_activities
    )
    est_new = len(candidates)
    list_pages = max(1, (len(raw_activities) + 99) // 100)
    needs_streams = req.detect_stops or req.fetch_elevation
    per_activity_strava = 1 + (1 if needs_streams else 0)
    est_strava = 1 + list_pages + (est_new * per_activity_strava)
    est_meteo = est_new if req.fetch_weather else 0

    return StravaSyncDryRunResponse(
        dry_run=True,
        estimated_new_activities=est_new,
        estimated_strava_requests=est_strava,
        estimated_meteo_requests=est_meteo,
    )


def create_sync_job(
    session: Session,
    after_ts: Optional[int],
    before_ts: Optional[int],
) -> SyncJob:
    """Create a queued SyncJob record in the database."""
    job = SyncJob(
        status="queued",
        after_ts=after_ts if (after_ts and after_ts > 0) else None,
        before_ts=before_ts,
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def get_sync_job(session: Session, job_id: str) -> SyncJob:
    """Fetch SyncJob by ID or raise 404."""
    job = session.get(SyncJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sync job not found")
    return job


def run_sync_job(job_id: str, req_data: Dict[str, Any], engine: Engine) -> None:
    """Background task worker executing Strava sync using an isolated DB session."""
    req = StravaSyncRequest.model_validate(req_data)
    with Session(engine) as session:
        job = session.get(SyncJob, job_id)
        if not job:
            logger.error(f"Background sync job {job_id} not found.")
            return

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        job.error_message = None
        session.add(job)
        session.commit()

        try:
            execute_sync_job(session, job, req)
            job.status = "completed"
            job.current_activity_name = None
            job.finished_at = datetime.now(timezone.utc)
            session.add(job)
            session.commit()
        except StravaRateLimitError as rate_exc:
            logger.warning(f"Sync job {job_id} paused due to Strava rate limit: {rate_exc}")
            session.rollback()
            paused_job = session.get(SyncJob, job_id)
            if paused_job:
                paused_job.status = "paused_rate_limit"
                paused_job.error_message = str(rate_exc)
                paused_job.finished_at = datetime.now(timezone.utc)
                session.add(paused_job)
                session.commit()
        except Exception as exc:
            logger.error(f"Sync job {job_id} failed: {exc}", exc_info=exc)
            session.rollback()
            failed_job = session.get(SyncJob, job_id)
            if failed_job:
                failed_job.status = "failed"
                failed_job.error_message = str(exc)
                failed_job.finished_at = datetime.now(timezone.utc)
                session.add(failed_job)
                session.commit()
