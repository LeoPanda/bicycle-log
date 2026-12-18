from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.activity import Activity


class ActivityElevationProfile(SQLModel, table=True):
    __tablename__ = "activity_elevation_profiles"

    activity_id: int = Field(
        primary_key=True,
        foreign_key="activities.id",
        ondelete="CASCADE",
        nullable=False,
    )
    status: str = Field(default="ok", nullable=False)
    profile_json: Optional[str] = Field(default=None)
    min_elevation_m: Optional[float] = Field(default=None)
    max_elevation_m: Optional[float] = Field(default=None)
    max_grade_pct: Optional[float] = Field(default=None)
    point_count: int = Field(default=0, nullable=False)
    fetched_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    activity: Optional["Activity"] = Relationship(back_populates="elevation_profile")
