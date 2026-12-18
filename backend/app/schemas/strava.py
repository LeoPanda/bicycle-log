from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.activity import JSTDatetime


class StravaSyncRequest(BaseModel):
    mode: Literal["latest", "days", "range", "all"] = "latest"
    days: Optional[int] = Field(default=None, ge=1)
    after_date: Optional[date] = None
    before_date: Optional[date] = None
    max_activities: int = Field(default=30, ge=1, le=100)
    skip_existing: bool = True
    detect_stops: bool = True
    detect_endpoints: bool = True
    fetch_elevation: bool = True
    fetch_weather: bool = True
    match_routes: bool = True
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_mode_options(self) -> "StravaSyncRequest":
        if self.mode == "days" and self.days is None:
            raise ValueError("days is required when mode is 'days'")
        if self.after_date and self.before_date and self.after_date > self.before_date:
            raise ValueError("after_date must be less than or equal to before_date")
        return self


class StravaSyncQueuedResponse(BaseModel):
    job_id: str
    status: str = "queued"


class StravaSyncDryRunResponse(BaseModel):
    dry_run: Literal[True] = True
    estimated_new_activities: int
    estimated_strava_requests: int
    estimated_meteo_requests: int


class SyncJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: Literal["queued", "running", "paused_rate_limit", "completed", "failed"]
    after_ts: Optional[int] = None
    before_ts: Optional[int] = None
    total_items: int = 0
    processed_items: int = 0
    new_count: int = 0
    detected_stops: int = 0
    created_places: int = 0
    current_activity_name: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[JSTDatetime] = None
    finished_at: Optional[JSTDatetime] = None
    created_at: Optional[JSTDatetime] = None


def _default_enrichment_targets() -> List[Literal["elevation", "weather"]]:
    return ["elevation", "weather"]


class BackfillEnrichmentRequest(BaseModel):
    targets: List[Literal["elevation", "weather"]] = Field(
        default_factory=_default_enrichment_targets,
        min_length=1,
    )
    limit: int = Field(default=25, ge=1, le=50)
    after_date: Optional[date] = None
    before_date: Optional[date] = None
    order: Literal["newest_first", "oldest_first"] = "newest_first"
    only_missing: bool = True
    skip_no_gps: bool = True
    retry_failed: bool = False
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "BackfillEnrichmentRequest":
        if self.after_date and self.before_date and self.after_date > self.before_date:
            raise ValueError("after_date must be less than or equal to before_date")
        return self


class BackfillEnrichmentResponse(BaseModel):
    dry_run: bool
    target_count: int
    processed_count: int
    elevation_updated: int
    weather_updated: int
    no_data_marked: int
    failed_count: int
    skipped_count: int


class BackfillEndpointsRequest(BaseModel):
    only_missing: bool = True
    after_date: Optional[date] = None
    before_date: Optional[date] = None
    limit: int = Field(default=50, ge=1, le=200)
    force_update: bool = False
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "BackfillEndpointsRequest":
        if self.after_date and self.before_date and self.after_date > self.before_date:
            raise ValueError("after_date must be less than or equal to before_date")
        return self


class BackfillEndpointsResponse(BaseModel):
    status: str = "success"
    dry_run: bool = False
    processed_activities: int = 0
    created_endpoint_logs: int = 0


class OAuthAuthorizeResponse(BaseModel):
    authorize_url: str


class OAuthStatusResponse(BaseModel):
    configured: bool
    has_client_credentials: bool
    source: Literal["oauth_tokens", "env", "none"]
    expires_at: Optional[JSTDatetime] = None
    updated_at: Optional[JSTDatetime] = None
