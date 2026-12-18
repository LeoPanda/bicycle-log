from typing import TYPE_CHECKING, List, Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, Relationship, SQLModel

from app.core.datetime_utils import utc_now_naive

if TYPE_CHECKING:
    from app.models.activity import Activity


class BikeBase(SQLModel):
    bike_code: str = Field(unique=True, index=True, nullable=False)
    name: str = Field(nullable=False)
    brand: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)
    registered_at: Optional[NaiveDatetime] = Field(default=None)
    notes: Optional[str] = Field(default=None)
    strava_gear_id: Optional[str] = Field(default=None, index=True)

class Bike(BikeBase, table=True):
    __tablename__ = "bikes"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: NaiveDatetime = Field(default_factory=utc_now_naive)
    updated_at: NaiveDatetime = Field(default_factory=utc_now_naive)

    activities: List["Activity"] = Relationship(back_populates="bike")

class BikeCreate(BikeBase):
    pass

class BikeUpdate(SQLModel):
    bike_code: Optional[str] = None
    name: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    registered_at: Optional[NaiveDatetime] = None
    notes: Optional[str] = None
    strava_gear_id: Optional[str] = None
