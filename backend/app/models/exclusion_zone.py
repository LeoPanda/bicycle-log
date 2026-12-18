from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class ExclusionZone(SQLModel, table=True):
    __tablename__ = "exclusion_zones"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, nullable=False)
    latitude: float = Field(nullable=False)
    longitude: float = Field(nullable=False)
    radius_meters: float = Field(default=600.0, nullable=False)
    anchor_place_id: str = Field(foreign_key="places.id", unique=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
