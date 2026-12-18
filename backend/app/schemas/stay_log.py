from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.activity import JSTDatetime
from app.services.image_service import normalize_image_url


class StayLogImageBase(BaseModel):
    image_url: str
    comment: Optional[str] = None
    display_order: int = 1


class StayLogImageCreate(StayLogImageBase):
    stay_log_id: int


class StayLogImageUpdate(BaseModel):
    comment: Optional[str] = None


class StayLogImageResponse(StayLogImageBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stay_log_id: int
    created_at: JSTDatetime
    updated_at: JSTDatetime

    @field_validator("image_url", mode="after")
    @classmethod
    def _normalize_url(cls, value: str) -> str:
        return normalize_image_url(value)


class StayLogBase(BaseModel):
    activity_id: int
    place_id: str
    arrived_at: datetime
    left_at: datetime
    stay_duration_seconds: int
    stay_latitude: float
    stay_longitude: float
    stay_type: Literal["stop", "start", "end"] = "stop"
    notes: Optional[str] = None


class StayLogCreate(StayLogBase):
    pass


class StayLogUpdate(BaseModel):
    stay_type: Optional[Literal["stop", "start", "end"]] = None
    notes: Optional[str] = None


class StayLogResponse(StayLogBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    arrived_at: JSTDatetime
    left_at: JSTDatetime
    created_at: JSTDatetime
    updated_at: JSTDatetime
    place_name: Optional[str] = None
    activity_name: Optional[str] = None
    images: List[StayLogImageResponse] = []


class UpdateStayLogPlaceRequest(BaseModel):
    place_id: str
    name: str
    address: Optional[str] = None
    latitude: float
    longitude: float
    category_name: Optional[str] = None
