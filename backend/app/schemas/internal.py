from typing import List

from pydantic import BaseModel, Field


class LogLevelRequest(BaseModel):
    level: str  # DEBUG, INFO, WARNING, ERROR, CRITICAL


class OrphanCleanupRequest(BaseModel):
    dry_run: bool = True
    min_age_hours: int = Field(default=24, ge=0)
    limit: int = Field(default=100, ge=1, le=500)


class OrphanCleanupResponse(BaseModel):
    dry_run: bool
    scanned_count: int
    orphan_count: int
    deleted_count: int
    skipped_recent_count: int
    orphan_paths: List[str] = Field(default_factory=list)
