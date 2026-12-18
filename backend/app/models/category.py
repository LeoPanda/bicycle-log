from typing import TYPE_CHECKING, List, Optional

from pydantic import NaiveDatetime
from sqlmodel import Field, Relationship, SQLModel

from app.core.datetime_utils import utc_now_naive

if TYPE_CHECKING:
    from app.models.place import Place


class PlaceCategoryBase(SQLModel):
    name: str = Field(unique=True, index=True, nullable=False)
    description: Optional[str] = Field(default=None)
    icon: Optional[str] = Field(default=None)
    sort_order: int = Field(default=100, index=True)

class PlaceCategory(PlaceCategoryBase, table=True):
    __tablename__ = "place_categories"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: NaiveDatetime = Field(default_factory=utc_now_naive)
    updated_at: NaiveDatetime = Field(default_factory=utc_now_naive)

    places: List["Place"] = Relationship(back_populates="category")

class PlaceCategoryCreate(PlaceCategoryBase):
    pass

class PlaceCategoryUpdate(SQLModel):
    name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    sort_order: Optional[int] = None
