from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from brief_common.db import get_db_session
from brief_common.pagination import clamp_limit
from brief_common.security import CurrentUser

from .cache import FeedCache
from .clients import InteractionClient, PostServiceClient, SocialGraphClient, UserServiceClient
from .config import settings
from .news import fetch_live_news
from .schemas import FeedResponse, LiveNewsResponse
from .service import home_feed

router = APIRouter(prefix="/api/v1/feed", tags=["feed"])
DbSession = Annotated[Session, Depends(get_db_session)]


def _cache(request: Request) -> FeedCache:
    return request.app.state.cache


@router.get("/home", response_model=FeedResponse)
def get_home_feed(
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> FeedResponse:
    return home_feed(
        session=session,
        social=request.app.state.social_graph,
        posts=request.app.state.posts,
        users=request.app.state.users,
        interactions=request.app.state.interactions,
        cache=_cache(request),
        settings=settings,
        viewer_id=principal.user_id,
        limit=clamp_limit(limit, maximum=settings.max_feed_limit),
        cursor=cursor,
    )


@router.get("/news", response_model=LiveNewsResponse)
def get_live_news(
    category: Literal["all", "world", "tech", "business", "science"] = "all",
    limit: int = Query(default=15, ge=1, le=30),
) -> LiveNewsResponse:
    return fetch_live_news(category=category, limit=limit)
