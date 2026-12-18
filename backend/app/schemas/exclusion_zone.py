from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.activity import JSTDatetime


class ExclusionZoneBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    latitude: float = Field(..., ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float = Field(..., ge=-180.0, le=180.0, allow_inf_nan=False)
    radius_meters: float = Field(default=600.0, ge=50.0, le=5000.0, allow_inf_nan=False)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("name must not be empty")
        return stripped


class ExclusionZoneCreate(ExclusionZoneBase):
    pass


class ExclusionZoneUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)
    radius_meters: Optional[float] = Field(default=None, ge=50.0, le=5000.0, allow_inf_nan=False)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("name must not be empty")
        return stripped

    @model_validator(mode="after")
    def validate_non_null_fields(self) -> "ExclusionZoneUpdate":
        for field_name in ("name", "latitude", "longitude", "radius_meters"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} must not be null")
        return self


class ExclusionZoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    latitude: float
    longitude: float
    radius_meters: float
    anchor_place_id: str
    stay_log_count: int = 0
    created_at: JSTDatetime
    updated_at: JSTDatetime


class ExclusionZoneDeleteResponse(BaseModel):
    status: str = "deleted"
    id: int
    anchor_place_deleted: bool


class ApplyExclusionZonesRequest(BaseModel):
    dry_run: bool = False
    overwrite_manual: bool = False
    delete_merged_places: bool = True


class ExclusionZoneApplyPreviewItem(BaseModel):
    place_id: str
    place_name: str
    stay_log_count: int
    distance_m: float
    target_zone_id: int
    target_zone_name: str
    will_delete: bool


class ApplyExclusionZonesResponse(BaseModel):
    dry_run: bool
    zone_count: int
    target_place_count: int
    reassigned_stay_logs_count: int
    migrated_place_tags_count: int
    deleted_places_count: int
    skipped_locked_count: int
    preview_items: List[ExclusionZoneApplyPreviewItem] = Field(default_factory=list)
