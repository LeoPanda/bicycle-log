from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.activity import ElevationProfileResponse, JSTDatetime


class RouteBase(BaseModel):
    name: str
    summary_polyline: Optional[str] = None


class RouteCreate(RouteBase):
    pass


class RouteUpdate(BaseModel):
    name: Optional[str] = None
    summary_polyline: Optional[str] = None


class RouteResponse(RouteBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: JSTDatetime
    updated_at: JSTDatetime


class RouteMatchRequest(BaseModel):
    polyline: str


class RouteDetectRequest(BaseModel):
    scope: Literal["incremental", "full_rebuild"] = "incremental"
    preserve_custom_names: bool = True
    preserve_manual_links: bool = True
    delete_orphans: bool = False
    dry_run: bool = False


class RouteDetectResponse(BaseModel):
    status: str = "success"
    dry_run: bool = False
    detected_routes: int
    grouped_activities: int
    deleted_orphans: int = 0


class RouteListItem(BaseModel):
    id: int
    name: str
    summary_polyline: Optional[str] = None
    activity_count: int
    created_at: JSTDatetime
    updated_at: JSTDatetime


class RouteWeatherSummary(BaseModel):
    weather_code: Optional[int] = None
    weather_label: Optional[str] = None
    temp_max_c: Optional[float] = None
    temp_min_c: Optional[float] = None


class RouteActivityItem(BaseModel):
    id: int
    name: str
    start_date: JSTDatetime
    distance_km: float
    moving_time: Optional[int] = None
    total_elevation_gain: float = 0.0
    summary_polyline: Optional[str] = None
    strava_url: str
    weather: Optional[RouteWeatherSummary] = None


class RouteDetailResponse(BaseModel):
    id: int
    name: str
    summary_polyline: Optional[str] = None
    activity_count: int
    representative_elevation_profile: Optional[ElevationProfileResponse] = None
    activities: List[RouteActivityItem] = Field(default_factory=list)
    created_at: JSTDatetime
    updated_at: JSTDatetime
