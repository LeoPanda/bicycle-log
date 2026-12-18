from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.activity import JSTDatetime


class PlaceBase(BaseModel):
    name: str
    category_id: Optional[int] = None
    address: Optional[str] = None
    latitude: float
    longitude: float
    comment: Optional[str] = None


class PlaceCreate(PlaceBase):
    id: str
    exclude_from_analytics: Optional[bool] = None


class PlaceUpdate(BaseModel):
    name: Optional[str] = None
    category_id: Optional[int] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    comment: Optional[str] = None
    exclude_from_analytics: Optional[bool] = None
    exclusion_locked: Optional[bool] = None


class PlaceResponse(PlaceBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    exclude_from_analytics: bool = False
    exclusion_locked: bool = False
    created_at: JSTDatetime
    updated_at: JSTDatetime


class PlaceListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    category_icon: Optional[str] = None
    address: Optional[str] = None
    latitude: float
    longitude: float
    comment: Optional[str] = None
    exclude_from_analytics: bool = False
    exclusion_locked: bool = False
    visit_count: int = 0
    created_at: Optional[JSTDatetime] = None
    updated_at: Optional[JSTDatetime] = None


class PlaceListResponse(BaseModel):
    items: List[PlaceListItem]
    total: int
    page: int
    per_page: int
    total_pages: int


class OverwritePlaceRequest(BaseModel):
    new_place_id: str
    name: str
    address: Optional[str] = None
    latitude: float
    longitude: float
    category_name: Optional[str] = None


class PlaceSearchQuery(BaseModel):
    lat: float
    lng: float
    radius: float = 2000.0
    q: Optional[str] = None


class NearbyPlaceItem(BaseModel):
    id: str
    name: str
    address: Optional[str] = ""
    latitude: float
    longitude: float
    category_name: str = "未分類"
    source: str = "local_db"
    distance_m: float


class ApplyExclusionRadiusRequest(BaseModel):
    overwrite_manual: bool = False
    radius_meters: float = Field(default=600.0, gt=0.0)
    dry_run: bool = False


class ExclusionPreviewPlace(BaseModel):
    id: str
    name: str
    distance_m: float
    exclude_from_analytics: bool
    exclusion_locked: bool


class ApplyExclusionRadiusResponse(BaseModel):
    dry_run: bool
    radius_meters: float
    matched_anchors: List[str]
    updated_count: int
    skipped_locked_count: int
    preview_places: List[ExclusionPreviewPlace] = Field(default_factory=list)
