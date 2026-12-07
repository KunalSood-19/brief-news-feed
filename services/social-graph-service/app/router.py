from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from brief_common.db import get_db_session
from brief_common.errors import AppError
from brief_common.events import enqueue_event
from brief_common.logging import get_logger
from brief_common.pagination import (
    clamp_limit,
    cursor_time,
    decode_cursor,
    encode_cursor,
    parse_cursor_datetime,
    parse_cursor_int,
)
from brief_common.security import CurrentUser, require_internal_token

from .clients import UserServiceClient
from .config import settings
from .models import Block, Follow, OutboxEvent
from .schemas import (
    BatchStatusRequest,
    BatchStatusResponse,
    BlockCheckResponse,
    BlockItem,
    BlockListResponse,
    BlockResponse,
    CountsResponse,
    FollowItem,
    FollowListResponse,
    FollowResponse,
    IdsResponse,
    RelationshipStatus,
    UserRef,
)

logger = get_logger("brief.social")

router = APIRouter(prefix="/api/v1", tags=["social-graph"])
internal_router = APIRouter(prefix="/internal", tags=["internal"])

DbSession = Annotated[Session, Depends(get_db_session)]


def _users(request: Request) -> UserServiceClient:
    return request.app.state.users


def _require_target(users: UserServiceClient, user_id: int) -> dict[str, Any]:
    profile = users.profile(user_id)
    if profile is None:
        raise AppError("USER_NOT_FOUND", "User not found.", 404)
    return profile


def _is_blocked(session: Session, user_a: int, user_b: int) -> bool:
    row = session.scalar(
        select(Block.blocker_id)
        .where(
            or_(
                and_(Block.blocker_id == user_a, Block.blocked_id == user_b),
                and_(Block.blocker_id == user_b, Block.blocked_id == user_a),
            )
        )
        .limit(1)
    )
    return row is not None


def _status(session: Session, viewer_id: int, target_id: int) -> RelationshipStatus:
    if viewer_id == target_id:
        return RelationshipStatus()
    return RelationshipStatus(
        following=session.get(Follow, (viewer_id, target_id)) is not None,
        followed_by=session.get(Follow, (target_id, viewer_id)) is not None,
        blocked_by_me=session.get(Block, (viewer_id, target_id)) is not None,
        blocked_me=session.get(Block, (target_id, viewer_id)) is not None,
    )


def _blocked_ids(session: Session, viewer_id: int) -> set[int]:
    outgoing = session.scalars(select(Block.blocked_id).where(Block.blocker_id == viewer_id)).all()
    incoming = session.scalars(select(Block.blocker_id).where(Block.blocked_id == viewer_id)).all()
    return set(outgoing) | set(incoming)


def _hydrate(users: UserServiceClient, user_ids: list[int]) -> dict[int, UserRef]:
    if not user_ids:
        return {}
    try:
        profiles = users.batch(user_ids)
    except Exception:
        logger.warning("profile_hydration_degraded")
        profiles = []
    by_id = {int(item["user_id"]): item for item in profiles}
    refs: dict[int, UserRef] = {}
    for user_id in user_ids:
        item = by_id.get(user_id)
        if item:
            refs[user_id] = UserRef(
                user_id=user_id,
                username=item["username"],
                display_name=item["display_name"],
                profile_image_url=item.get("profile_image_url"),
            )
        else:
            refs[user_id] = UserRef(
                user_id=user_id,
                username=f"user{user_id}",
                display_name="Unavailable profile",
                profile_image_url=None,
            )
    return refs


@router.put("/follows/{user_id}", response_model=FollowResponse)
def follow_user(
    user_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> FollowResponse:
    if user_id == principal.user_id:
        raise AppError("SELF_FOLLOW", "You cannot follow yourself.", 400)
    users = _users(request)
    _require_target(users, user_id)
    if _is_blocked(session, principal.user_id, user_id):
        raise AppError("BLOCKED_RELATIONSHIP", "You cannot follow this account.", 409)

    existing = session.get(Follow, (principal.user_id, user_id))
    if existing is not None:
        return FollowResponse(following=True, changed=False)

    session.add(Follow(follower_id=principal.user_id, followed_id=user_id))
    enqueue_event(
        session,
        event_type="USER_FOLLOWED",
        entity_id=user_id,
        payload={"follower_id": principal.user_id, "followed_id": user_id},
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return FollowResponse(following=True, changed=False)
    return FollowResponse(following=True, changed=True)


@router.delete("/follows/{user_id}", response_model=FollowResponse)
def unfollow_user(
    user_id: int,
    session: DbSession,
    principal: CurrentUser,
) -> FollowResponse:
    if user_id == principal.user_id:
        raise AppError("SELF_FOLLOW", "You cannot unfollow yourself.", 400)
    row = session.get(Follow, (principal.user_id, user_id))
    if row is None:
        return FollowResponse(following=False, changed=False)
    session.delete(row)
    enqueue_event(
        session,
        event_type="USER_UNFOLLOWED",
        entity_id=user_id,
        payload={"follower_id": principal.user_id, "followed_id": user_id},
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return FollowResponse(following=False, changed=True)


@router.put("/blocks/{user_id}", response_model=BlockResponse)
def block_user(
    user_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> BlockResponse:
    if user_id == principal.user_id:
        raise AppError("SELF_BLOCK", "You cannot block yourself.", 400)
    _require_target(_users(request), user_id)

    existing = session.get(Block, (principal.user_id, user_id))
    changed = existing is None
    if existing is None:
        session.add(Block(blocker_id=principal.user_id, blocked_id=user_id))
        enqueue_event(
            session,
            event_type="USER_BLOCKED",
            entity_id=user_id,
            payload={"blocker_id": principal.user_id, "blocked_id": user_id},
            source_service=settings.service_name,
            outbox_model=OutboxEvent,
        )

    # Blocking severs follows in both directions.
    removed = session.scalars(
        select(Follow).where(
            or_(
                and_(Follow.follower_id == principal.user_id, Follow.followed_id == user_id),
                and_(Follow.follower_id == user_id, Follow.followed_id == principal.user_id),
            )
        )
    ).all()
    for relation in removed:
        session.delete(relation)
        enqueue_event(
            session,
            event_type="USER_UNFOLLOWED",
            entity_id=relation.followed_id,
            payload={
                "follower_id": relation.follower_id,
                "followed_id": relation.followed_id,
            },
            source_service=settings.service_name,
            outbox_model=OutboxEvent,
        )

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return BlockResponse(blocked=True, changed=False)
    return BlockResponse(blocked=True, changed=changed or bool(removed))


@router.delete("/blocks/{user_id}", response_model=BlockResponse)
def unblock_user(
    user_id: int,
    session: DbSession,
    principal: CurrentUser,
) -> BlockResponse:
    row = session.get(Block, (principal.user_id, user_id))
    if row is None:
        return BlockResponse(blocked=False, changed=False)
    session.delete(row)
    enqueue_event(
        session,
        event_type="USER_UNBLOCKED",
        entity_id=user_id,
        payload={"blocker_id": principal.user_id, "blocked_id": user_id},
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return BlockResponse(blocked=False, changed=True)


@router.get("/follows/{user_id}", response_model=RelationshipStatus)
def relationship(
    user_id: int,
    session: DbSession,
    principal: CurrentUser,
) -> RelationshipStatus:
    return _status(session, principal.user_id, user_id)


@router.get("/users/{user_id}/followers", response_model=FollowListResponse)
def followers(
    user_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> FollowListResponse:
    users = _users(request)
    _require_target(users, user_id)
    if user_id != principal.user_id and _is_blocked(session, principal.user_id, user_id):
        raise AppError("USER_NOT_FOUND", "User not found.", 404)

    limit = clamp_limit(limit)
    query = select(Follow).where(Follow.followed_id == user_id)
    cursor_data = decode_cursor(cursor, settings.effective_cursor_secret)
    if cursor_data:
        query = query.where(
            tuple_(Follow.created_at, Follow.follower_id)
            < tuple_(
                parse_cursor_datetime(cursor_data.get("created_at")),
                parse_cursor_int(cursor_data.get("user_id")),
            )
        )
    rows = session.scalars(
        query.order_by(Follow.created_at.desc(), Follow.follower_id.desc()).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            {
                "created_at": cursor_time(rows[-1].created_at),
                "user_id": rows[-1].follower_id,
            },
            settings.effective_cursor_secret,
        )
        if has_more and rows
        else None
    )

    hidden = _blocked_ids(session, principal.user_id)
    visible = [row for row in rows if row.follower_id not in hidden]
    refs = _hydrate(users, [row.follower_id for row in visible])
    return FollowListResponse(
        items=[
            FollowItem(user=refs[row.follower_id], followed_at=row.created_at) for row in visible
        ],
        next_cursor=next_cursor,
    )


@router.get("/users/{user_id}/following", response_model=FollowListResponse)
def following(
    user_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> FollowListResponse:
    users = _users(request)
    _require_target(users, user_id)
    if user_id != principal.user_id and _is_blocked(session, principal.user_id, user_id):
        raise AppError("USER_NOT_FOUND", "User not found.", 404)

    limit = clamp_limit(limit)
    query = select(Follow).where(Follow.follower_id == user_id)
    cursor_data = decode_cursor(cursor, settings.effective_cursor_secret)
    if cursor_data:
        query = query.where(
            tuple_(Follow.created_at, Follow.followed_id)
            < tuple_(
                parse_cursor_datetime(cursor_data.get("created_at")),
                parse_cursor_int(cursor_data.get("user_id")),
            )
        )
    rows = session.scalars(
        query.order_by(Follow.created_at.desc(), Follow.followed_id.desc()).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            {
                "created_at": cursor_time(rows[-1].created_at),
                "user_id": rows[-1].followed_id,
            },
            settings.effective_cursor_secret,
        )
        if has_more and rows
        else None
    )

    hidden = _blocked_ids(session, principal.user_id)
    visible = [row for row in rows if row.followed_id not in hidden]
    refs = _hydrate(users, [row.followed_id for row in visible])
    return FollowListResponse(
        items=[
            FollowItem(user=refs[row.followed_id], followed_at=row.created_at) for row in visible
        ],
        next_cursor=next_cursor,
    )


@router.get("/blocks", response_model=BlockListResponse)
def list_blocks(
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> BlockListResponse:
    limit = clamp_limit(limit)
    query = select(Block).where(Block.blocker_id == principal.user_id)
    cursor_data = decode_cursor(cursor, settings.effective_cursor_secret)
    if cursor_data:
        query = query.where(
            tuple_(Block.created_at, Block.blocked_id)
            < tuple_(
                parse_cursor_datetime(cursor_data.get("created_at")),
                parse_cursor_int(cursor_data.get("user_id")),
            )
        )
    rows = session.scalars(
        query.order_by(Block.created_at.desc(), Block.blocked_id.desc()).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            {"created_at": cursor_time(rows[-1].created_at), "user_id": rows[-1].blocked_id},
            settings.effective_cursor_secret,
        )
        if has_more and rows
        else None
    )
    refs = _hydrate(_users(request), [row.blocked_id for row in rows])
    return BlockListResponse(
        items=[BlockItem(user=refs[row.blocked_id], blocked_at=row.created_at) for row in rows],
        next_cursor=next_cursor,
    )


@internal_router.get("/follows/{user_id}/following-ids", response_model=IdsResponse)
def following_ids(
    user_id: int,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> IdsResponse:
    ids = session.scalars(
        select(Follow.followed_id)
        .where(Follow.follower_id == user_id)
        .order_by(Follow.created_at.desc())
        .limit(settings.max_following_ids)
    ).all()
    return IdsResponse(user_ids=list(ids))


@internal_router.get("/blocks/{user_id}/ids", response_model=IdsResponse)
def blocked_ids(
    user_id: int,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> IdsResponse:
    return IdsResponse(user_ids=sorted(_blocked_ids(session, user_id)))


@internal_router.get("/relationships/status", response_model=RelationshipStatus)
def internal_status(
    session: DbSession,
    viewer_id: int = Query(ge=1),
    target_id: int = Query(ge=1),
    _: None = Depends(require_internal_token(settings)),
) -> RelationshipStatus:
    return _status(session, viewer_id, target_id)


@internal_router.post("/relationships/batch", response_model=BatchStatusResponse)
def internal_batch_status(
    payload: BatchStatusRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> BatchStatusResponse:
    ids = list(dict.fromkeys(payload.user_ids))
    following = set(
        session.scalars(
            select(Follow.followed_id).where(
                Follow.follower_id == payload.viewer_id, Follow.followed_id.in_(ids)
            )
        ).all()
    )
    followed_by = set(
        session.scalars(
            select(Follow.follower_id).where(
                Follow.followed_id == payload.viewer_id, Follow.follower_id.in_(ids)
            )
        ).all()
    )
    blocked_by_me = set(
        session.scalars(
            select(Block.blocked_id).where(
                Block.blocker_id == payload.viewer_id, Block.blocked_id.in_(ids)
            )
        ).all()
    )
    blocked_me = set(
        session.scalars(
            select(Block.blocker_id).where(
                Block.blocked_id == payload.viewer_id, Block.blocker_id.in_(ids)
            )
        ).all()
    )
    items = {
        str(user_id): RelationshipStatus(
            following=user_id in following,
            followed_by=user_id in followed_by,
            blocked_by_me=user_id in blocked_by_me,
            blocked_me=user_id in blocked_me,
        )
        for user_id in ids
    }
    return BatchStatusResponse(items=items)


@internal_router.get("/users/{user_id}/counts", response_model=CountsResponse)
def counts(
    user_id: int,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> CountsResponse:
    followers_count = session.scalar(
        select(func.count()).select_from(Follow).where(Follow.followed_id == user_id)
    )
    following_count = session.scalar(
        select(func.count()).select_from(Follow).where(Follow.follower_id == user_id)
    )
    return CountsResponse(
        followers_count=int(followers_count or 0),
        following_count=int(following_count or 0),
    )


@internal_router.get("/blocks/check", response_model=BlockCheckResponse)
def block_check(
    session: DbSession,
    user_a: int = Query(ge=1),
    user_b: int = Query(ge=1),
    _: None = Depends(require_internal_token(settings)),
) -> BlockCheckResponse:
    return BlockCheckResponse(blocked=_is_blocked(session, user_a, user_b))
