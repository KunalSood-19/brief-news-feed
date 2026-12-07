from __future__ import annotations

from pydantic import Field

from brief_common.schemas import BriefModel, UTCDateTime


class MediaOut(BriefModel):
    media_id: str
    owner_id: int
    purpose: str
    status: str
    post_id: int | None = None
    width: int
    height: int
    size_bytes: int
    content_type: str
    url: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class AttachRequest(BriefModel):
    post_id: int = Field(ge=1)
    owner_id: int = Field(ge=1)


class DetachRequest(BriefModel):
    post_id: int = Field(ge=1)
