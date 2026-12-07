from __future__ import annotations

from pydantic import Field

from brief_common.schemas import BriefModel, UTCDateTime


class RelationshipStatus(BriefModel):
    following: bool = False
    followed_by: bool = False
    blocked_by_me: bool = False
    blocked_me: bool = False


class FollowResponse(BriefModel):
    following: bool
    changed: bool


class BlockResponse(BriefModel):
    blocked: bool
    changed: bool


class CountsResponse(BriefModel):
    followers_count: int
    following_count: int


class UserRef(BriefModel):
    user_id: int
    username: str
    display_name: str
    profile_image_url: str | None = None


class FollowItem(BriefModel):
    user: UserRef
    followed_at: UTCDateTime


class FollowListResponse(BriefModel):
    items: list[FollowItem]
    next_cursor: str | None = None


class BlockItem(BriefModel):
    user: UserRef
    blocked_at: UTCDateTime


class BlockListResponse(BriefModel):
    items: list[BlockItem]
    next_cursor: str | None = None


class IdsResponse(BriefModel):
    user_ids: list[int]


class BatchStatusRequest(BriefModel):
    viewer_id: int
    user_ids: list[int] = Field(min_length=1, max_length=100)


class BatchStatusResponse(BriefModel):
    items: dict[str, RelationshipStatus]


class BlockCheckResponse(BriefModel):
    blocked: bool
