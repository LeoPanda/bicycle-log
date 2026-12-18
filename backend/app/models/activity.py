from typing import TYPE_CHECKING, List, Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, Relationship, SQLModel

from app.core.datetime_utils import utc_now_naive

if TYPE_CHECKING:
    from app.models.bike import Bike
    from app.models.elevation_profile import ActivityElevationProfile
    from app.models.route import Route
    from app.models.stay_log import StayLog
    from app.models.weather import ActivityWeather


class ActivityBase(SQLModel):
    name: str = Field(nullable=False)
    bike_id: Optional[int] = Field(default=None, foreign_key="bikes.id")
    start_date: NaiveDatetime = Field(nullable=False)
    distance: float = Field(default=0.0)
    moving_time: Optional[int] = Field(default=None)
    elapsed_time: Optional[int] = Field(default=None)
    total_elevation_gain: float = Field(default=0.0)
    calories: Optional[float] = Field(default=None)
    summary_polyline: Optional[str] = Field(default=None)
    route_id: Optional[int] = Field(default=None, foreign_key="routes.id")

class Activity(ActivityBase, table=True):
    __tablename__ = "activities"

    id: int = Field(primary_key=True)  # Strava Activity ID
    created_at: NaiveDatetime = Field(default_factory=utc_now_naive)
    updated_at: NaiveDatetime = Field(default_factory=utc_now_naive)

    bike: Optional["Bike"] = Relationship(back_populates="activities")
    route: Optional["Route"] = Relationship(back_populates="activities")
    stay_logs: List["StayLog"] = Relationship(back_populates="activity")
    elevation_profile: Optional["ActivityElevationProfile"] = Relationship(
        back_populates="activity",
        sa_relationship_kwargs={"uselist": False, "cascade": "all, delete-orphan"},
    )
    weather: Optional["ActivityWeather"] = Relationship(
        back_populates="activity",
        sa_relationship_kwargs={"uselist": False, "cascade": "all, delete-orphan"},
    )

class ActivityCreate(ActivityBase):
    id: int

class ActivityUpdate(SQLModel):
    name: Optional[str] = None
    bike_id: Optional[int] = None
    start_date: Optional[NaiveDatetime] = None
    distance: Optional[float] = None
    moving_time: Optional[int] = None
    elapsed_time: Optional[int] = None
    total_elevation_gain: Optional[float] = None
    calories: Optional[float] = None
    summary_polyline: Optional[str] = None
    route_id: Optional[int] = None
