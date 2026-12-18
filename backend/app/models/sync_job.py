import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class SyncJob(SQLModel, table=True):
    __tablename__ = "sync_jobs"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    status: str = Field(default="queued", nullable=False)
    after_ts: Optional[int] = Field(default=None)
    before_ts: Optional[int] = Field(default=None)
    total_items: int = Field(default=0, nullable=False)
    processed_items: int = Field(default=0, nullable=False)
    new_count: int = Field(default=0, nullable=False)
    detected_stops: int = Field(default=0, nullable=False)
    created_places: int = Field(default=0, nullable=False)
    current_activity_name: Optional[str] = Field(default=None)
    error_message: Optional[str] = Field(default=None)
    started_at: Optional[datetime] = Field(default=None)
    finished_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
