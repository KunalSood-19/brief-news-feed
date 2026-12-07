from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator, model_validator

from brief_common.schemas import BriefModel, UTCDateTime


class CreatePostRequest(BriefModel):
    body: str | None = Field(default=None, max_length=1000)
    media_id: str | None = Field(default=None, max_length=36)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def _content_required(self):
        if not self.body and not self.media_id:
            raise ValueError("A post needs text, an image, or both.")
        return self


class UpdatePostRequest(BriefModel):
    body: str | None = Field(default=None, max_length=1000)
    media_id: str | None = Field(default=None, max_length=36)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def _at_least_one(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        return self


class PostOut(BriefModel):
    post_id: int
    author_id: int
    body: str | None = None
    media_id: str | None = None
    media_url: str | None = None
    status: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class PostListResponse(BriefModel):
    items: list[PostOut]
    next_cursor: str | None = None


class VisibilityRequest(BriefModel):
    post_id: int
    viewer_id: int


class VisibilityResponse(BriefModel):
    visible: bool
    reason: str | None = None
    post: PostOut | None = None


class BatchVisibilityRequest(BriefModel):
    post_ids: list[int] = Field(min_length=1, max_length=100)
    viewer_id: int


class BatchVisibilityResponse(BriefModel):
    items: list[PostOut]


class InternalStatusRequest(BriefModel):
    status: Literal["HIDDEN", "ACTIVE"]
    actor_id: int
    reason: str = Field(min_length=3, max_length=500)


class BatchPostsRequest(BriefModel):
    post_ids: list[int] = Field(min_length=1, max_length=100)
