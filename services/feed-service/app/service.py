from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from brief_common.logging import get_logger
from brief_common.models import utcnow

from .cache import FeedCache
from .clients import InteractionClient, PostServiceClient, SocialGraphClient, UserServiceClient
from .config import Settings
from .models import FollowingProjection, ProjectionState
from .schemas import AuthorSummary, FeedItem, FeedResponse, InteractionSummary

logger = get_logger("brief.feed")


def _projection_ids(session: Session, viewer_id: int) -> list[int]:
    return list(
        session.scalars(
            select(FollowingProjection.followed_id)
            .where(FollowingProjection.user_id == viewer_id)
            .order_by(FollowingProjection.followed_id.asc())
        ).all()
    )


def following_ids(
    session: Session,
    social: SocialGraphClient,
    settings: Settings,
    viewer_id: int,
) -> list[int]:
    """Return followees from the local projection, refreshing it when stale.

    The projection is the normal read path. If it has never been built and the
    social graph is unavailable, we degrade to an own-posts-only feed rather
    than failing the whole request.
    """
    state = session.get(ProjectionState, viewer_id)
    now = utcnow()
    if state is not None:
        age = (now - state.synced_at).total_seconds()
        if age < settings.following_projection_ttl_seconds:
            return _projection_ids(session, viewer_id)

    try:
        ids = social.following_ids(viewer_id)
    except Exception:
        logger.warning("following_projection_refresh_failed", extra={"viewer_id": viewer_id})
        if state is not None:
            return _projection_ids(session, viewer_id)
        return []

    session.execute(
        delete(FollowingProjection).where(FollowingProjection.user_id == viewer_id)
    )
    for followed_id in dict.fromkeys(ids):
        if followed_id == viewer_id:
            continue
        session.add(
            FollowingProjection(
                user_id=viewer_id,
                followed_id=followed_id,
                created_at=now,
            )
        )
    if state is None:
        session.add(ProjectionState(user_id=viewer_id, synced_at=now))
    else:
        state.synced_at = now
    session.commit()
    return [value for value in dict.fromkeys(ids) if value != viewer_id]


def _author_summaries(
    users: UserServiceClient,
    author_ids: list[int],
) -> dict[int, AuthorSummary]:
    try:
        profiles = users.batch(author_ids)
    except Exception:
        logger.warning("author_hydration_degraded", extra={"authors": len(author_ids)})
        profiles = []
    by_id = {int(item["user_id"]): item for item in profiles if "user_id" in item}
    result: dict[int, AuthorSummary] = {}
    for author_id in author_ids:
        item = by_id.get(author_id)
        if item is None:
            result[author_id] = AuthorSummary(
                user_id=author_id,
                username=f"user{author_id}",
                display_name="Unavailable profile",
            )
        else:
            result[author_id] = AuthorSummary(
                user_id=author_id,
                username=str(item.get("username") or f"user{author_id}"),
                display_name=str(item.get("display_name") or "Unavailable profile"),
                profile_image_url=item.get("profile_image_url"),
            )
    return result


def _interaction_summaries(
    interactions: InteractionClient,
    post_ids: list[int],
    viewer_id: int,
) -> dict[int, InteractionSummary]:
    try:
        raw = interactions.summaries(post_ids, viewer_id)
    except Exception:
        logger.warning("interaction_hydration_degraded", extra={"posts": len(post_ids)})
        raw = {}
    result: dict[int, InteractionSummary] = {}
    for post_id in post_ids:
        item = raw.get(str(post_id)) or {}
        result[post_id] = InteractionSummary(
            likes_count=int(item.get("likes_count") or 0),
            comments_count=int(item.get("comments_count") or 0),
            liked_by_me=bool(item.get("liked_by_me")),
        )
    return result


def _candidate_page(
    *,
    session: Session,
    social: SocialGraphClient,
    posts: PostServiceClient,
    cache: FeedCache,
    settings: Settings,
    viewer_id: int,
    limit: int,
    cursor: str | None,
) -> tuple[list[int], str | None, bool]:
    if cursor is None:
        cached = cache.get_first_page(viewer_id, limit)
        if cached is not None:
            return cached["post_ids"], cached["next_cursor"], True

    authors = following_ids(session, social, settings, viewer_id)
    if viewer_id not in authors:
        authors.append(viewer_id)
    result = posts.candidates(
        viewer_id=viewer_id,
        author_ids=authors,
        limit=limit,
        cursor=cursor,
    )
    post_ids = [int(item["post_id"]) for item in result.get("items", [])]
    next_cursor = result.get("next_cursor")
    if cursor is None:
        cache.set_first_page(viewer_id, limit, post_ids, next_cursor)
    return post_ids, next_cursor, False


def home_feed(
    *,
    session: Session,
    social: SocialGraphClient,
    posts: PostServiceClient,
    users: UserServiceClient,
    interactions: InteractionClient,
    cache: FeedCache,
    settings: Settings,
    viewer_id: int,
    limit: int,
    cursor: str | None,
) -> FeedResponse:
    post_ids, next_cursor, cache_hit = _candidate_page(
        session=session,
        social=social,
        posts=posts,
        cache=cache,
        settings=settings,
        viewer_id=viewer_id,
        limit=limit,
        cursor=cursor,
    )
    if not post_ids:
        return FeedResponse(items=[], next_cursor=next_cursor, cache_hit=cache_hit)

    # Visibility is revalidated on every request, including cache hits. If the
    # post service cannot confirm visibility we fail closed with a 503.
    visible = posts.visibility_batch(post_ids, viewer_id)
    visible_by_id = {int(item["post_id"]): item for item in visible}
    ordered = [visible_by_id[post_id] for post_id in post_ids if post_id in visible_by_id]
    if not ordered:
        return FeedResponse(items=[], next_cursor=next_cursor, cache_hit=cache_hit)

    author_ids = list(dict.fromkeys(int(item["author_id"]) for item in ordered))
    authors = _author_summaries(users, author_ids)
    summaries = _interaction_summaries(
        interactions, [int(item["post_id"]) for item in ordered], viewer_id
    )

    items: list[FeedItem] = []
    for post in ordered:
        post_id = int(post["post_id"])
        author_id = int(post["author_id"])
        items.append(
            FeedItem(
                post_id=post_id,
                body=post.get("body"),
                media_url=post.get("media_url"),
                created_at=post["created_at"],
                author=authors[author_id],
                interactions=summaries[post_id],
                is_own=author_id == viewer_id,
            )
        )
    return FeedResponse(items=items, next_cursor=next_cursor, cache_hit=cache_hit)
