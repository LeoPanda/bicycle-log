import hmac
import logging
import os
import subprocess
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, status
from sqlmodel import Session

from app.core.config import settings
from app.core.database import RESOLVED_DB_PATH, get_session
from app.schemas.internal import LogLevelRequest, OrphanCleanupRequest, OrphanCleanupResponse
from app.services.image_service import cleanup_orphan_images

router = APIRouter(prefix="/api/internal", tags=["internal"])

def verify_ai_token(x_ai_token: str = Header(None)):
    env_token = os.environ.get("INTERNAL_AI_TOKEN", settings.INTERNAL_AI_TOKEN)
    if not env_token or not x_ai_token or not hmac.compare_digest(x_ai_token, env_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized AI Agent Access"
        )
    return True

@router.post("/logger/level", dependencies=[Depends(verify_ai_token)])
def set_dynamic_log_level(payload: LogLevelRequest):
    target_level = payload.level.upper()
    numeric_level = getattr(logging, target_level, None)

    if numeric_level is None:
        raise HTTPException(status_code=400, detail=f"Invalid log level: {payload.level}")

    logging.getLogger().setLevel(numeric_level)

    logging.getLogger("app.core.logger").info(
        f"ログレベルが動的に変更されました: {target_level}",
        extra={"log_id": "system-dynamic-level-change"}
    )

    return {"status": "success", "current_level": target_level}


@router.get("/litestream/status", dependencies=[Depends(verify_ai_token)])
def litestream_status():
    bucket = getattr(settings, "GCS_LITESTREAM_BACKUP_BUCKET", "")
    if not bucket:
        return {
            "status": "disabled",
            "message": "GCS_LITESTREAM_BACKUP_BUCKET is not set.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    try:
        db_path = RESOLVED_DB_PATH or "/app/data/app.db"
        res = subprocess.run(
            ["litestream", "generations", "-config", "/etc/litestream.yml", db_path],
            capture_output=True,
            text=True,
            timeout=5,
        )
        payload = {
            "status": "active" if res.returncode == 0 else "degraded",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "output": res.stdout.strip(),
        }
        if res.returncode != 0 and res.stderr.strip():
            payload["error"] = res.stderr.strip()
        return payload
    except Exception as e:
        return {
            "status": "unknown",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error": str(e),
        }


@router.post(
    "/images/cleanup-orphans",
    response_model=OrphanCleanupResponse,
    dependencies=[Depends(verify_ai_token)],
)
def trigger_orphan_image_cleanup(
    dry_run: Optional[bool] = Query(None),
    min_age_hours: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=500),
    payload: Optional[OrphanCleanupRequest] = Body(default=None),
    session: Session = Depends(get_session),
):
    eff_dry_run = dry_run if dry_run is not None else (payload.dry_run if payload is not None else True)
    eff_min_age = min_age_hours if min_age_hours is not None else (payload.min_age_hours if payload is not None else 24)
    eff_limit = limit if limit is not None else (payload.limit if payload is not None else 100)
    return cleanup_orphan_images(
        session=session,
        dry_run=eff_dry_run,
        min_age_hours=eff_min_age,
        limit=eff_limit,
    )
