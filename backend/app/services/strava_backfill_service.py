import logging
from datetime import datetime, time, timezone
from typing import List, Tuple
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, status
from sqlmodel import Session, col, select

from app.models.activity import Activity
from app.models.elevation_profile import ActivityElevationProfile
from app.models.stay_log import StayLog
from app.models.weather import ActivityWeather
from app.schemas.strava import (
    BackfillEndpointsRequest,
    BackfillEndpointsResponse,
    BackfillEnrichmentRequest,
    BackfillEnrichmentResponse,
)
from app.services.elevation_service import fetch_and_save_elevation_profile
from app.services.strava_client import (
    StravaRateLimitError,
    get_strava_access_token,
    has_strava_credentials,
)
from app.services.strava_parser import process_activity_endpoints
from app.services.weather_service import fetch_and_save_weather

logger = logging.getLogger("app.services.strava_backfill")
JST = ZoneInfo("Asia/Tokyo")


def _needs_enrichment_target(
    existing_status: str | None,
    only_missing: bool,
    retry_failed: bool,
) -> bool:
    if not only_missing:
        return True
    if existing_status is None:
        return True
    if retry_failed and existing_status in ("no_data", "error"):
        return True
    return False


def _jst_date_range_to_utc_bounds(
    after_date,
    before_date,
) -> Tuple[datetime | None, datetime | None]:
    after_utc = None
    before_utc = None
    if after_date:
        dt_after = datetime.combine(after_date, time.min, tzinfo=JST)
        after_utc = dt_after.astimezone(timezone.utc).replace(tzinfo=None)
    if before_date:
        dt_before = datetime.combine(before_date, time.max, tzinfo=JST)
        before_utc = dt_before.astimezone(timezone.utc).replace(tzinfo=None)
    return after_utc, before_utc


def run_backfill_enrichment(
    session: Session,
    req: BackfillEnrichmentRequest,
) -> BackfillEnrichmentResponse:
    """Backfill elevation profiles and/or weather with guardrails and dry_run support."""
    query = select(Activity)
    after_utc, before_utc = _jst_date_range_to_utc_bounds(req.after_date, req.before_date)
    if after_utc is not None:
        query = query.where(Activity.start_date >= after_utc)
    if before_utc is not None:
        query = query.where(Activity.start_date <= before_utc)

    order_col = (
        col(Activity.start_date).desc()
        if req.order == "newest_first"
        else col(Activity.start_date).asc()
    )
    activities = session.exec(query.order_by(order_col)).all()

    want_elev = "elevation" in req.targets
    want_weather = "weather" in req.targets

    selected: List[Tuple[Activity, bool, bool]] = []
    skipped_count = 0

    for act in activities:
        if req.skip_no_gps and not act.summary_polyline:
            skipped_count += 1
            continue

        elev_rec = session.get(ActivityElevationProfile, act.id) if want_elev else None
        weather_rec = session.get(ActivityWeather, act.id) if want_weather else None

        do_elev = want_elev and _needs_enrichment_target(
            elev_rec.status if elev_rec else None, req.only_missing, req.retry_failed
        )
        do_weather = want_weather and _needs_enrichment_target(
            weather_rec.status if weather_rec else None, req.only_missing, req.retry_failed
        )

        if not do_elev and not do_weather:
            continue

        selected.append((act, do_elev, do_weather))
        if len(selected) >= req.limit:
            break

    if req.dry_run:
        return BackfillEnrichmentResponse(
            dry_run=True,
            target_count=len(selected),
            processed_count=0,
            elevation_updated=0,
            weather_updated=0,
            no_data_marked=0,
            failed_count=0,
            skipped_count=skipped_count,
        )

    needs_strava_token = any(do_elev for _, do_elev, _ in selected)
    if needs_strava_token and not has_strava_credentials(session):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strava API credentials are missing for elevation backfill.",
        )

    processed_count = 0
    elevation_updated = 0
    weather_updated = 0
    no_data_marked = 0
    failed_count = 0

    strava_token: str | None = None
    with httpx.Client(timeout=20.0) as client:
        if needs_strava_token:
            try:
                strava_token = get_strava_access_token(client, session=session)
            except StravaRateLimitError as exc:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=str(exc),
                )

        for act, do_elev, do_weather in selected:
            if do_elev:
                try:
                    elev_res = fetch_and_save_elevation_profile(
                        session,
                        act.id,
                        force=True,
                        client=client,
                        access_token=strava_token,
                    )
                    if elev_res.status == "ok":
                        elevation_updated += 1
                    elif elev_res.status == "no_data":
                        no_data_marked += 1
                    else:
                        failed_count += 1
                except StravaRateLimitError as exc:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=str(exc),
                    )

            if do_weather:
                w_res = fetch_and_save_weather(session, act.id, force=True, client=client)
                if w_res.status == "ok":
                    weather_updated += 1
                elif w_res.status == "no_data":
                    no_data_marked += 1
                else:
                    failed_count += 1

            processed_count += 1

    return BackfillEnrichmentResponse(
        dry_run=False,
        target_count=len(selected),
        processed_count=processed_count,
        elevation_updated=elevation_updated,
        weather_updated=weather_updated,
        no_data_marked=no_data_marked,
        failed_count=failed_count,
        skipped_count=skipped_count,
    )


def _activity_has_endpoints(session: Session, activity_id: int) -> bool:
    logs = session.exec(
        select(StayLog.stay_type).where(
            StayLog.activity_id == activity_id,
            col(StayLog.stay_type).in_(["start", "end"]),
        )
    ).all()
    types_present = set(logs)
    return "start" in types_present and "end" in types_present


def backfill_activity_endpoints_v23(
    session: Session,
    req: BackfillEndpointsRequest,
) -> BackfillEndpointsResponse:
    """Backfill activity start/end StayLogs with v2.3.0 guardrails and dry_run."""
    query = select(Activity).where(Activity.summary_polyline != None)  # noqa: E711
    after_utc, before_utc = _jst_date_range_to_utc_bounds(req.after_date, req.before_date)
    if after_utc is not None:
        query = query.where(Activity.start_date >= after_utc)
    if before_utc is not None:
        query = query.where(Activity.start_date <= before_utc)

    activities = session.exec(query.order_by(col(Activity.start_date).desc())).all()

    targets: List[Activity] = []
    for act in activities:
        if req.only_missing and not req.force_update and _activity_has_endpoints(session, act.id):
            continue
        targets.append(act)
        if len(targets) >= req.limit:
            break

    if req.dry_run:
        return BackfillEndpointsResponse(
            status="success",
            dry_run=True,
            processed_activities=len(targets),
            created_endpoint_logs=0,
        )

    created_total = 0
    for act in targets:
        created_total += process_activity_endpoints(
            session, act, force_update=req.force_update
        )

    return BackfillEndpointsResponse(
        status="success",
        dry_run=False,
        processed_activities=len(targets),
        created_endpoint_logs=created_total,
    )
