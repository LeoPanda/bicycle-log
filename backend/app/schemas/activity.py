from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.core.datetime_utils import JST, to_aware_utc, to_jst_datetime  # noqa: F401
from app.services.image_service import normalize_image_url

JSTDatetime = Annotated[datetime, AfterValidator(to_jst_datetime)]


class ElevationPoint(BaseModel):
    d: float
    a: float
    g: float


class ElevationProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    activity_id: int
    status: Literal["ok", "no_data", "error"]
    points: List[ElevationPoint] = Field(default_factory=list)
    min_elevation_m: Optional[float] = None
    max_elevation_m: Optional[float] = None
    max_grade_pct: Optional[float] = None
    point_count: int = 0
    fetched_at: JSTDatetime


class ActivityWeatherResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    activity_id: int
    status: Literal["ok", "no_data", "error"]
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    weather_code: Optional[int] = None
    weather_label: Optional[str] = None
    temp_max_c: Optional[float] = None
    temp_min_c: Optional[float] = None
    humidity_max_pct: Optional[int] = None
    humidity_min_pct: Optional[int] = None
    wind_speed_max_ms: Optional[float] = None
    wind_direction_max_deg: Optional[int] = None
    wind_speed_min_ms: Optional[float] = None
    wind_direction_min_deg: Optional[int] = None
    provider: str = "open-meteo"
    fetched_at: JSTDatetime


class ActivityTagItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: Optional[JSTDatetime] = None


class ActivityStayLogImageItem(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="allow")

    id: int
    stay_log_id: int
    image_url: str
    comment: Optional[str] = None
    display_order: int = 1
    created_at: JSTDatetime
    updated_at: JSTDatetime

    @field_validator("image_url", mode="after")
    @classmethod
    def _normalize_url(cls, value: str) -> str:
        return normalize_image_url(value)


class ActivityStayLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="allow")

    id: int
    activity_id: int
    place_id: str
    arrived_at: JSTDatetime
    left_at: JSTDatetime
    stay_duration_seconds: int
    stay_latitude: float
    stay_longitude: float
    stay_type: str = "stop"
    notes: Optional[str] = None
    created_at: JSTDatetime
    updated_at: JSTDatetime
    place_name: str = ""
    place_address: str = ""
    category_name: str = "未分類"
    category_icon: str = "map-pin"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    images: List[ActivityStayLogImageItem] = Field(default_factory=list)


class ActivityBase(BaseModel):
    name: str
    bike_id: Optional[int] = None
    start_date: datetime
    distance: float = 0.0
    moving_time: Optional[int] = None
    elapsed_time: Optional[int] = None
    total_elevation_gain: float = 0.0
    calories: Optional[float] = None
    summary_polyline: Optional[str] = None
    route_id: Optional[int] = None


class ActivityCreate(ActivityBase):
    id: int


class ActivityUpdate(BaseModel):
    name: Optional[str] = None
    bike_id: Optional[int] = None
    start_date: Optional[datetime] = None
    distance: Optional[float] = None
    moving_time: Optional[int] = None
    elapsed_time: Optional[int] = None
    total_elevation_gain: Optional[float] = None
    calories: Optional[float] = None
    summary_polyline: Optional[str] = None
    route_id: Optional[int] = None


class ActivityResponse(ActivityBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    start_date: JSTDatetime
    created_at: JSTDatetime
    updated_at: JSTDatetime


class ActivityDetailResponse(ActivityResponse):
    model_config = ConfigDict(from_attributes=True, extra="allow")

    bike_name: str = "未設定"
    strava_url: str
    stay_logs: List[ActivityStayLogItem] = Field(default_factory=list)
    tags: List[ActivityTagItem] = Field(default_factory=list)
    elevation_profile: Optional[ElevationProfileResponse] = None
    weather: Optional[ActivityWeatherResponse] = None


class ActivityListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    bike_id: Optional[int] = None
    bike_name: Optional[str] = None
    start_date: JSTDatetime
    distance: float
    moving_time: Optional[int] = None
    elapsed_time: Optional[int] = None
    total_elevation_gain: float
    calories: Optional[float] = None
    summary_polyline: Optional[str] = None
    route_id: Optional[int] = None
    stay_count: int = 0
    tags: List[ActivityTagItem] = Field(default_factory=list)
    created_at: Optional[JSTDatetime] = None
    updated_at: Optional[JSTDatetime] = None


class ActivityListResponse(BaseModel):
    items: List[ActivityListItem]
    total: int
    page: int
    per_page: int
    total_pages: int


class ActivitySyncRequest(BaseModel):
    after_timestamp: Optional[int] = None
    force_all: bool = False
