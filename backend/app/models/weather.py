from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.activity import Activity


class ActivityWeather(SQLModel, table=True):
    __tablename__ = "activity_weather"

    activity_id: int = Field(
        primary_key=True,
        foreign_key="activities.id",
        ondelete="CASCADE",
        nullable=False,
    )
    status: str = Field(default="ok", nullable=False)
    latitude: Optional[float] = Field(default=None)
    longitude: Optional[float] = Field(default=None)
    weather_code: Optional[int] = Field(default=None)
    weather_label: Optional[str] = Field(default=None)
    temp_max_c: Optional[float] = Field(default=None)
    temp_min_c: Optional[float] = Field(default=None)
    humidity_max_pct: Optional[int] = Field(default=None)
    humidity_min_pct: Optional[int] = Field(default=None)
    wind_speed_max_ms: Optional[float] = Field(default=None)
    wind_direction_max_deg: Optional[int] = Field(default=None)
    wind_speed_min_ms: Optional[float] = Field(default=None)
    wind_direction_min_deg: Optional[int] = Field(default=None)
    provider: str = Field(default="open-meteo", nullable=False)
    fetched_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    activity: Optional["Activity"] = Relationship(back_populates="weather")
