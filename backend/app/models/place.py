from typing import TYPE_CHECKING, List, Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, Relationship, SQLModel

from app.core.datetime_utils import utc_now_naive

if TYPE_CHECKING:
    from app.models.category import PlaceCategory
    from app.models.stay_log import StayLog


class PlaceBase(SQLModel):
    name: str = Field(nullable=False)
    category_id: Optional[int] = Field(default=None, foreign_key="place_categories.id")
    address: Optional[str] = Field(default=None)
    latitude: float = Field(nullable=False)
    longitude: float = Field(nullable=False)
    comment: Optional[str] = Field(default=None)
    exclude_from_analytics: bool = Field(default=False, nullable=False)
    exclusion_locked: bool = Field(default=False, nullable=False)

class Place(PlaceBase, table=True):
    __tablename__ = "places"

    id: str = Field(primary_key=True)  # Google Place ID or custom UUID
    created_at: NaiveDatetime = Field(default_factory=utc_now_naive)
    updated_at: NaiveDatetime = Field(default_factory=utc_now_naive)

    category: Optional["PlaceCategory"] = Relationship(back_populates="places")
    stay_logs: List["StayLog"] = Relationship(back_populates="place")

class PlaceCreate(PlaceBase):
    id: str

class PlaceUpdate(SQLModel):
    name: Optional[str] = None
    category_id: Optional[int] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    comment: Optional[str] = None
    exclude_from_analytics: Optional[bool] = None
    exclusion_locked: Optional[bool] = None
