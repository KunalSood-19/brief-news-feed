from __future__ import annotations

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from brief_common.events import EventEnvelope

from .cache import build_cache
from .config import settings
from .models import FollowingProjection

cache = build_cache(settings)


def _int(payload: dict, key: str, fallback: str | int | None = None) -> int:
    value = payload.get(key, fallback)
    if value is None:
        raise ValueError(f"event payload is missing {key}")
    return int(value)


def _invalidate_author_feed(session: Session, author_id: int) -> None:
    followers = session.scalars(
        select(FollowingProjection.user_id)
        .where(FollowingProjection.followed_id == author_id)
        .limit(settings.max_cached_followers)
    ).all()
    cache.invalidate_users([*followers, author_id])


def handle_user_followed(session: Session, envelope: EventEnvelope) -> None:
    payload = envelope.payload
    follower_id = _int(payload, "follower_id")
    followed_id = _int(payload, "followed_id")
    if follower_id == followed_id:
        return
    if session.get(FollowingProjection, (follower_id, followed_id)) is None:
        session.add(
            FollowingProjection(
                user_id=follower_id,
                followed_id=followed_id,
            )
        )
    cache.invalidate_users([follower_id])


def handle_user_unfollowed(session: Session, envelope: EventEnvelope) -> None:
    payload = envelope.payload
    follower_id = _int(payload, "follower_id")
    followed_id = _int(payload, "followed_id")
    session.execute(
        delete(FollowingProjection).where(
            FollowingProjection.user_id == follower_id,
            FollowingProjection.followed_id == followed_id,
        )
    )
    cache.invalidate_users([follower_id])


def handle_user_blocked(session: Session, envelope: EventEnvelope) -> None:
    payload = envelope.payload
    blocker_id = _int(payload, "blocker_id")
    blocked_id = _int(payload, "blocked_id")
    session.execute(
        delete(FollowingProjection).where(
            or_(
                (FollowingProjection.user_id == blocker_id)
                & (FollowingProjection.followed_id == blocked_id),
                (FollowingProjection.user_id == blocked_id)
                & (FollowingProjection.followed_id == blocker_id),
            )
        )
    )
    cache.invalidate_users([blocker_id, blocked_id])


def handle_user_unblocked(session: Session, envelope: EventEnvelope) -> None:
    payload = envelope.payload
    cache.invalidate_users(
        [_int(payload, "blocker_id"), _int(payload, "blocked_id")]
    )


def handle_post_created(session: Session, envelope: EventEnvelope) -> None:
    _invalidate_author_feed(session, _int(envelope.payload, "author_id", envelope.entity_id))


def handle_post_deleted(session: Session, envelope: EventEnvelope) -> None:
    _invalidate_author_feed(session, _int(envelope.payload, "author_id", envelope.entity_id))


def handle_post_hidden(session: Session, envelope: EventEnvelope) -> None:
    _invalidate_author_feed(session, _int(envelope.payload, "author_id", envelope.entity_id))


def handle_post_restored(session: Session, envelope: EventEnvelope) -> None:
    _invalidate_author_feed(session, _int(envelope.payload, "author_id", envelope.entity_id))


handlers = {
    "USER_FOLLOWED": handle_user_followed,
    "USER_UNFOLLOWED": handle_user_unfollowed,
    "USER_BLOCKED": handle_user_blocked,
    "USER_UNBLOCKED": handle_user_unblocked,
    "POST_CREATED": handle_post_created,
    "POST_DELETED": handle_post_deleted,
    "POST_HIDDEN": handle_post_hidden,
    "POST_RESTORED": handle_post_restored,
}
