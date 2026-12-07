from __future__ import annotations

import re
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import select, tuple_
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

from .clients import MediaClient, SocialGraphClient
from .config import settings
from .models import OutboxEvent, Post
from .schemas import (
    BatchPostsRequest,
    BatchVisibilityRequest,
    BatchVisibilityResponse,
    CreatePostRequest,
    InternalStatusRequest,
    PostListResponse,
    PostOut,
    UpdatePostRequest,
    VisibilityRequest,
    VisibilityResponse,
)

logger = get_logger("brief.posts")

router = APIRouter(prefix="/api/v1/posts", tags=["posts"])
users_router = APIRouter(prefix="/api/v1/users", tags=["posts"])
internal_router = APIRouter(prefix="/internal/posts", tags=["internal"])

DbSession = Annotated[Session, Depends(get_db_session)]
IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,64}$")


def _social(request: Request) -> SocialGraphClient:
    return request.app.state.social_graph


def _media(request: Request) -> MediaClient:
    return request.app.state.media


def _to_out(post: Post) -> PostOut:
    return PostOut(
        post_id=post.post_id,
        author_id=post.author_id,
        body=post.body,
        media_id=post.media_id,
        media_url=f"/api/v1/media/{post.media_id}" if post.media_id else None,
        status=post.status,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


def _validate_media(
    media: MediaClient,
    media_id: str,
    owner_id: int,
    *,
    expected_post_id: int | None = None,
) -> dict[str, Any]:
    metadata = media.metadata(media_id)
    if metadata is None:
        raise AppError("INVALID_MEDIA", "The referenced image does not exist.", 400)
    if metadata.get("owner_id") != owner_id:
        raise AppError("INVALID_MEDIA", "You do not own this image.", 403)
    if metadata.get("purpose") != "POST":
        raise AppError("INVALID_MEDIA", "This image was not uploaded for a post.", 400)
    if metadata.get("status") == "DELETED":
        raise AppError("INVALID_MEDIA", "This image has been removed.", 400)
    attached_to = metadata.get("post_id")
    if attached_to is not None and expected_post_id is not None and attached_to != expected_post_id:
        raise AppError("MEDIA_ALREADY_USED", "This image is already attached to another post.", 409)
    if expected_post_id is None and attached_to is not None:
        raise AppError("MEDIA_ALREADY_USED", "This image is already attached to a post.", 409)
    return metadata


def _idempotency_key(header_value: str | None) -> str:
    if header_value is None:
        return str(uuid.uuid4())
    value = header_value.strip()
    if not IDEMPOTENCY_RE.match(value):
        raise AppError(
            "INVALID_IDEMPOTENCY_KEY",
            "Idempotency-Key must be 8–64 URL-safe characters.",
            422,
        )
    return value


def _blocked_set(social: SocialGraphClient, viewer_id: int) -> set[int]:
    return social.blocked_ids(viewer_id)


def _ensure_visible(post: Post, viewer_id: int, blocked: set[int]) -> None:
    if post.status != "ACTIVE":
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    if post.author_id != viewer_id and post.author_id in blocked:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)


def _page(
    session: Session,
    query,
    *,
    limit: int,
    cursor: str | None,
    viewer_id: int,
) -> PostListResponse:
    cursor_data = decode_cursor(cursor, settings.effective_cursor_secret)
    if cursor_data:
        query = query.where(
            tuple_(Post.created_at, Post.post_id)
            < tuple_(
                parse_cursor_datetime(cursor_data.get("created_at")),
                parse_cursor_int(cursor_data.get("post_id")),
            )
        )
    rows = session.scalars(
        query.order_by(Post.created_at.desc(), Post.post_id.desc()).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            {"created_at": cursor_time(rows[-1].created_at), "post_id": rows[-1].post_id},
            settings.effective_cursor_secret,
        )
        if has_more and rows
        else None
    )
    return PostListResponse(items=[_to_out(row) for row in rows], next_cursor=next_cursor)


@router.post("", response_model=PostOut, status_code=201)
def create_post(
    payload: CreatePostRequest,
    request: Request,
    response: Response,
    session: DbSession,
    principal: CurrentUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> PostOut:
    key = _idempotency_key(idempotency_key)
    existing = session.scalar(
        select(Post).where(Post.author_id == principal.user_id, Post.request_key == key)
    )
    if existing is not None:
        if existing.body == payload.body and existing.media_id == payload.media_id and existing.status == "ACTIVE":
            response.status_code = 200
            response.headers["X-Idempotent-Replay"] = "true"
            return _to_out(existing)
        raise AppError(
            "IDEMPOTENCY_CONFLICT",
            "This idempotency key was already used with different content.",
            409,
        )

    if payload.media_id:
        _validate_media(_media(request), payload.media_id, principal.user_id)

    post = Post(
        author_id=principal.user_id,
        body=payload.body,
        media_id=payload.media_id,
        status="ACTIVE",
        request_key=key,
    )
    session.add(post)
    try:
        session.flush()
        if payload.media_id:
            _media(request).attach(payload.media_id, post.post_id, principal.user_id)
        enqueue_event(
            session,
            event_type="POST_CREATED",
            entity_id=post.post_id,
            payload={
                "post_id": post.post_id,
                "author_id": post.author_id,
                "has_media": bool(post.media_id),
                "created_at": post.created_at.isoformat(timespec="microseconds"),
            },
            source_service=settings.service_name,
            outbox_model=OutboxEvent,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        existing = session.scalar(
            select(Post).where(Post.author_id == principal.user_id, Post.request_key == key)
        )
        if (
            existing is not None
            and existing.body == payload.body
            and existing.media_id == payload.media_id
            and existing.status == "ACTIVE"
        ):
            response.status_code = 200
            response.headers["X-Idempotent-Replay"] = "true"
            return _to_out(existing)
        raise AppError(
            "IDEMPOTENCY_CONFLICT",
            "This idempotency key was already used with different content.",
            409,
        ) from exc
    return _to_out(post)


@router.get("", response_model=PostListResponse)
def list_posts(
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    author_id: int = Query(ge=1),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> PostListResponse:
    blocked = _blocked_set(_social(request), principal.user_id)
    if author_id != principal.user_id and author_id in blocked:
        raise AppError("USER_NOT_FOUND", "User not found.", 404)
    limit = clamp_limit(limit)
    query = select(Post).where(Post.author_id == author_id, Post.status == "ACTIVE")
    return _page(session, query, limit=limit, cursor=cursor, viewer_id=principal.user_id)


@users_router.get("/{user_id}/posts", response_model=PostListResponse)
def profile_posts(
    user_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> PostListResponse:
    blocked = _blocked_set(_social(request), principal.user_id)
    if user_id != principal.user_id and user_id in blocked:
        raise AppError("USER_NOT_FOUND", "User not found.", 404)
    limit = clamp_limit(limit)
    query = select(Post).where(Post.author_id == user_id, Post.status == "ACTIVE")
    return _page(session, query, limit=limit, cursor=cursor, viewer_id=principal.user_id)


@router.get("/{post_id}", response_model=PostOut)
def get_post(
    post_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> PostOut:
    post = session.get(Post, post_id)
    if post is None:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    _ensure_visible(post, principal.user_id, _blocked_set(_social(request), principal.user_id))
    return _to_out(post)


@router.patch("/{post_id}", response_model=PostOut)
def update_post(
    post_id: int,
    payload: UpdatePostRequest,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> PostOut:
    post = session.get(Post, post_id)
    if post is None:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    if post.author_id != principal.user_id:
        raise AppError("FORBIDDEN", "You can only edit your own posts.", 403)
    if post.status != "ACTIVE":
        raise AppError("POST_NOT_EDITABLE", "This post can no longer be edited.", 409)

    data = payload.model_dump(exclude_unset=True)
    new_body = data.get("body", post.body)
    new_media = data.get("media_id", post.media_id)
    if new_body is None and new_media is None:
        raise AppError("EMPTY_POST", "A post needs text, an image, or both.", 422)

    old_media = post.media_id
    if "media_id" in data and new_media:
        if new_media != old_media:
            _validate_media(_media(request), new_media, principal.user_id)
    if "body" in data:
        post.body = new_body
    if "media_id" in data:
        post.media_id = new_media

    try:
        session.flush()
        if new_media and new_media != old_media:
            _media(request).attach(new_media, post.post_id, principal.user_id)
        enqueue_event(
            session,
            event_type="POST_UPDATED",
            entity_id=post.post_id,
            payload={
                "post_id": post.post_id,
                "author_id": post.author_id,
                "has_media": bool(post.media_id),
            },
            source_service=settings.service_name,
            outbox_model=OutboxEvent,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    if old_media and old_media != post.media_id:
        try:
            _media(request).detach(old_media, post.post_id)
        except Exception:
            logger.warning("old_media_detach_failed", extra={"post_id": post.post_id})
    return _to_out(post)


@router.delete("/{post_id}", status_code=204)
def delete_post(
    post_id: int,
    session: DbSession,
    principal: CurrentUser,
) -> Response:
    post = session.get(Post, post_id)
    if post is None:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    if post.author_id != principal.user_id:
        raise AppError("FORBIDDEN", "You can only delete your own posts.", 403)
    if post.status == "DELETED":
        return Response(status_code=204)
    post.status = "DELETED"
    enqueue_event(
        session,
        event_type="POST_DELETED",
        entity_id=post.post_id,
        payload={
            "post_id": post.post_id,
            "author_id": post.author_id,
            "media_id": post.media_id,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return Response(status_code=204)


@internal_router.get("/detail/{post_id}", response_model=PostOut)
def internal_get_post(
    post_id: int,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> PostOut:
    post = session.get(Post, post_id)
    if post is None:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    return _to_out(post)


@internal_router.post("/visibility", response_model=VisibilityResponse)
def internal_visibility(
    payload: VisibilityRequest,
    request: Request,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> VisibilityResponse:
    post = session.get(Post, payload.post_id)
    if post is None:
        return VisibilityResponse(visible=False, reason="NOT_FOUND")
    if post.status != "ACTIVE":
        return VisibilityResponse(visible=False, reason=post.status)
    if post.author_id != payload.viewer_id:
        blocked = _blocked_set(_social(request), payload.viewer_id)
        if post.author_id in blocked:
            return VisibilityResponse(visible=False, reason="BLOCKED")
    return VisibilityResponse(visible=True, post=_to_out(post))


@internal_router.post("/visibility/batch", response_model=BatchVisibilityResponse)
def internal_visibility_batch(
    payload: BatchVisibilityRequest,
    request: Request,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> BatchVisibilityResponse:
    rows = session.scalars(select(Post).where(Post.post_id.in_(payload.post_ids))).all()
    blocked = _blocked_set(_social(request), payload.viewer_id)
    by_id = {row.post_id: row for row in rows}
    visible: list[PostOut] = []
    for post_id in payload.post_ids:
        post = by_id.get(post_id)
        if post is None or post.status != "ACTIVE":
            continue
        if post.author_id != payload.viewer_id and post.author_id in blocked:
            continue
        visible.append(_to_out(post))
    return BatchVisibilityResponse(items=visible)


@internal_router.get("/candidates", response_model=PostListResponse)
def internal_candidates(
    request: Request,
    session: DbSession,
    viewer_id: int = Query(ge=1),
    author_ids: str = Query(min_length=1, max_length=8000),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    _: None = Depends(require_internal_token(settings)),
) -> PostListResponse:
    try:
        authors = {int(value) for value in author_ids.split(",") if value.strip()}
    except ValueError as exc:
        raise AppError("INVALID_AUTHOR_IDS", "author_ids must be a comma-separated list of integers.", 422) from exc
    if not authors or len(authors) > 1000:
        raise AppError("INVALID_AUTHOR_IDS", "Provide between 1 and 1000 author ids.", 422)

    blocked = _blocked_set(_social(request), viewer_id)
    authors -= blocked
    if not authors:
        return PostListResponse(items=[], next_cursor=None)

    query = select(Post).where(Post.status == "ACTIVE", Post.author_id.in_(authors))
    return _page(session, query, limit=limit, cursor=cursor, viewer_id=viewer_id)


@internal_router.post("/batch", response_model=PostListResponse)
def internal_batch(
    payload: BatchPostsRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> PostListResponse:
    rows = session.scalars(select(Post).where(Post.post_id.in_(payload.post_ids))).all()
    by_id = {row.post_id: row for row in rows}
    return PostListResponse(
        items=[_to_out(by_id[post_id]) for post_id in payload.post_ids if post_id in by_id],
        next_cursor=None,
    )


@internal_router.post("/{post_id}/status", response_model=PostOut)
def internal_set_status(
    post_id: int,
    payload: InternalStatusRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> PostOut:
    post = session.get(Post, post_id)
    if post is None:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    if post.status == "DELETED":
        raise AppError("POST_DELETED", "A deleted post cannot be moderated.", 409)

    target = payload.status
    if target == post.status:
        return _to_out(post)
    if target == "HIDDEN" and post.status != "ACTIVE":
        raise AppError("INVALID_STATUS_TRANSITION", "Only an active post can be hidden.", 409)
    if target == "ACTIVE" and post.status != "HIDDEN":
        raise AppError("INVALID_STATUS_TRANSITION", "Only a hidden post can be restored.", 409)

    post.status = target
    enqueue_event(
        session,
        event_type="POST_HIDDEN" if target == "HIDDEN" else "POST_RESTORED",
        entity_id=post.post_id,
        payload={
            "post_id": post.post_id,
            "author_id": post.author_id,
            "actor_id": payload.actor_id,
            "reason": payload.reason,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return _to_out(post)
