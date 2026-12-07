from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import delete, func, select, tuple_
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

from .clients import PostServiceClient, UserServiceClient
from .config import settings
from .models import Comment, Like, OutboxEvent
from .schemas import (
    AuthorSummary,
    CommentListResponse,
    CommentOut,
    CreateCommentRequest,
    InteractionSummary,
    LikeResponse,
    SummariesRequest,
    SummariesResponse,
)

logger = get_logger("brief.interactions")

router = APIRouter(prefix="/api/v1", tags=["interactions"])
internal_router = APIRouter(prefix="/internal/interactions", tags=["internal"])

DbSession = Annotated[Session, Depends(get_db_session)]


def _posts(request: Request) -> PostServiceClient:
    return request.app.state.posts


def _users(request: Request) -> UserServiceClient:
    return request.app.state.users


def _ensure_visible(request: Request, post_id: int, viewer_id: int) -> None:
    result = _posts(request).visibility(post_id, viewer_id)
    if not result.get("visible"):
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)


def _like_count(session: Session, post_id: int) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(Like).where(Like.post_id == post_id)
        )
        or 0
    )


def _comment_count(session: Session, post_id: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(Comment)
            .where(Comment.post_id == post_id, Comment.status == "ACTIVE")
        )
        or 0
    )


def _summary(session: Session, post_id: int, viewer_id: int) -> InteractionSummary:
    return InteractionSummary(
        likes_count=_like_count(session, post_id),
        comments_count=_comment_count(session, post_id),
        liked_by_me=session.get(Like, (post_id, viewer_id)) is not None,
    )


def _author_summaries(
    users: UserServiceClient, author_ids: list[int]
) -> dict[int, AuthorSummary]:
    try:
        profiles = users.batch(author_ids)
    except Exception:
        logger.warning("comment_author_hydration_degraded")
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


def _comment_out(comment: Comment, author: AuthorSummary | None = None) -> CommentOut:
    return CommentOut(
        comment_id=comment.comment_id,
        post_id=comment.post_id,
        author_id=comment.author_id,
        body=comment.body,
        status=comment.status,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
        author=author,
    )


@router.put("/posts/{post_id}/like", response_model=LikeResponse)
def like_post(
    post_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> LikeResponse:
    _ensure_visible(request, post_id, principal.user_id)
    existing = session.get(Like, (post_id, principal.user_id))
    if existing is not None:
        return LikeResponse(
            liked=True, changed=False, likes_count=_like_count(session, post_id)
        )

    session.add(Like(post_id=post_id, user_id=principal.user_id))
    enqueue_event(
        session,
        event_type="POST_LIKED",
        entity_id=post_id,
        payload={"post_id": post_id, "user_id": principal.user_id},
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return LikeResponse(
            liked=True, changed=False, likes_count=_like_count(session, post_id)
        )
    return LikeResponse(liked=True, changed=True, likes_count=_like_count(session, post_id))


@router.delete("/posts/{post_id}/like", response_model=LikeResponse)
def unlike_post(
    post_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> LikeResponse:
    _ensure_visible(request, post_id, principal.user_id)
    existing = session.get(Like, (post_id, principal.user_id))
    if existing is None:
        return LikeResponse(
            liked=False, changed=False, likes_count=_like_count(session, post_id)
        )
    session.delete(existing)
    enqueue_event(
        session,
        event_type="POST_UNLIKED",
        entity_id=post_id,
        payload={"post_id": post_id, "user_id": principal.user_id},
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return LikeResponse(liked=False, changed=True, likes_count=_like_count(session, post_id))


@router.get("/posts/{post_id}/interactions", response_model=InteractionSummary)
def post_interactions(
    post_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> InteractionSummary:
    _ensure_visible(request, post_id, principal.user_id)
    return _summary(session, post_id, principal.user_id)


@router.get("/posts/{post_id}/comments", response_model=CommentListResponse)
def list_comments(
    post_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> CommentListResponse:
    _ensure_visible(request, post_id, principal.user_id)
    limit = clamp_limit(limit)
    query = select(Comment).where(Comment.post_id == post_id, Comment.status == "ACTIVE")
    cursor_data = decode_cursor(cursor, settings.effective_cursor_secret)
    if cursor_data:
        query = query.where(
            tuple_(Comment.created_at, Comment.comment_id)
            < tuple_(
                parse_cursor_datetime(cursor_data.get("created_at")),
                parse_cursor_int(cursor_data.get("comment_id")),
            )
        )
    rows = session.scalars(
        query.order_by(Comment.created_at.desc(), Comment.comment_id.desc()).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            {
                "created_at": cursor_time(rows[-1].created_at),
                "comment_id": rows[-1].comment_id,
            },
            settings.effective_cursor_secret,
        )
        if has_more and rows
        else None
    )
    authors = _author_summaries(_users(request), list(dict.fromkeys(row.author_id for row in rows)))
    return CommentListResponse(
        items=[_comment_out(row, authors.get(row.author_id)) for row in rows],
        next_cursor=next_cursor,
    )


@router.post("/posts/{post_id}/comments", response_model=CommentOut, status_code=201)
def create_comment(
    post_id: int,
    payload: CreateCommentRequest,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> CommentOut:
    _ensure_visible(request, post_id, principal.user_id)
    comment = Comment(
        post_id=post_id,
        author_id=principal.user_id,
        body=payload.body,
        status="ACTIVE",
    )
    session.add(comment)
    session.flush()
    enqueue_event(
        session,
        event_type="COMMENT_CREATED",
        entity_id=comment.comment_id,
        payload={
            "comment_id": comment.comment_id,
            "post_id": post_id,
            "author_id": principal.user_id,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    author = _author_summaries(_users(request), [principal.user_id]).get(principal.user_id)
    return _comment_out(comment, author)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: int,
    session: DbSession,
    principal: CurrentUser,
) -> Response:
    comment = session.get(Comment, comment_id)
    if comment is None or comment.status == "DELETED":
        raise AppError("COMMENT_NOT_FOUND", "Comment not found.", 404)
    if comment.author_id != principal.user_id and not principal.is_moderator:
        raise AppError("FORBIDDEN", "You cannot delete this comment.", 403)

    comment.status = "DELETED"
    enqueue_event(
        session,
        event_type="COMMENT_DELETED",
        entity_id=comment.comment_id,
        payload={
            "comment_id": comment.comment_id,
            "post_id": comment.post_id,
            "author_id": comment.author_id,
            "actor_id": principal.user_id,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return Response(status_code=204)


@internal_router.post("/summaries", response_model=SummariesResponse)
def summaries(
    payload: SummariesRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> SummariesResponse:
    post_ids = list(dict.fromkeys(payload.post_ids))
    like_counts = dict(
        session.execute(
            select(Like.post_id, func.count())
            .where(Like.post_id.in_(post_ids))
            .group_by(Like.post_id)
        ).all()
    )
    comment_counts = dict(
        session.execute(
            select(Comment.post_id, func.count())
            .where(Comment.post_id.in_(post_ids), Comment.status == "ACTIVE")
            .group_by(Comment.post_id)
        ).all()
    )
    liked = set(
        session.scalars(
            select(Like.post_id).where(
                Like.user_id == payload.viewer_id, Like.post_id.in_(post_ids)
            )
        ).all()
    )
    items = {
        str(post_id): InteractionSummary(
            likes_count=int(like_counts.get(post_id, 0)),
            comments_count=int(comment_counts.get(post_id, 0)),
            liked_by_me=post_id in liked,
        )
        for post_id in post_ids
    }
    return SummariesResponse(items=items)


@internal_router.get("/posts/{post_id}/counts", response_model=InteractionSummary)
def internal_counts(
    post_id: int,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> InteractionSummary:
    return InteractionSummary(
        likes_count=_like_count(session, post_id),
        comments_count=_comment_count(session, post_id),
    )
