from __future__ import annotations

from brief_common.schemas import BriefModel, UTCDateTime


class AuthorSummary(BriefModel):
    user_id: int
    username: str
    display_name: str
    profile_image_url: str | None = None


class InteractionSummary(BriefModel):
    likes_count: int = 0
    comments_count: int = 0
    liked_by_me: bool = False


class FeedItem(BriefModel):
    post_id: int
    body: str | None = None
    media_url: str | None = None
    created_at: UTCDateTime
    author: AuthorSummary
    interactions: InteractionSummary
    is_own: bool = False


class FeedResponse(BriefModel):
    items: list[FeedItem]
    next_cursor: str | None = None
    cache_hit: bool = False


class LiveNewsItem(BriefModel):
    id: str
    title: str
    summary: str
    url: str
    source: str
    category: str
    published_at: UTCDateTime


class LiveNewsResponse(BriefModel):
    items: list[LiveNewsItem]
    category: str
    fetched_at: UTCDateTime
    live: bool = True
