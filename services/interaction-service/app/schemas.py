from __future__ import annotations

from pydantic import Field, field_validator

from brief_common.schemas import BriefModel, UTCDateTime


class AuthorSummary(BriefModel):
    user_id: int
    username: str
    display_name: str
    profile_image_url: str | None = None


class LikeResponse(BriefModel):
    liked: bool
    changed: bool
    likes_count: int


class InteractionSummary(BriefModel):
    likes_count: int = 0
    comments_count: int = 0
    liked_by_me: bool = False


class CreateCommentRequest(BriefModel):
    body: str = Field(min_length=1, max_length=1000)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Comment cannot be empty.")
        return value


class CommentOut(BriefModel):
    comment_id: int
    post_id: int
    author_id: int
    body: str
    status: str
    created_at: UTCDateTime
    updated_at: UTCDateTime
    author: AuthorSummary | None = None


class CommentListResponse(BriefModel):
    items: list[CommentOut]
    next_cursor: str | None = None


class SummariesRequest(BriefModel):
    post_ids: list[int] = Field(min_length=1, max_length=100)
    viewer_id: int


class SummariesResponse(BriefModel):
    items: dict[str, InteractionSummary]
