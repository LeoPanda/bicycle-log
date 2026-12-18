from typing import List

from pydantic import BaseModel, ConfigDict

from app.schemas.activity import JSTDatetime


class TagBase(BaseModel):
    name: str


class TagCreate(TagBase):
    pass


class TagSyncRequest(BaseModel):
    tag_ids: List[int]


class TagResponse(TagBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: JSTDatetime
