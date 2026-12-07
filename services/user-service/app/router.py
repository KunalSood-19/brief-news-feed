from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from brief_common.db import get_db_session
from brief_common.errors import AppError
from brief_common.events import enqueue_event
from brief_common.logging import get_logger
from brief_common.security import CurrentUser, require_internal_token

from .clients import MediaClient, SocialGraphClient
from .config import settings
from .models import OutboxEvent, Profile
from .schemas import (
    ProfileBatchRequest,
    ProfileBatchResponse,
    ProfileMeta,
    ProfileOut,
    ProfileUpsertRequest,
    SearchResponse,
    SearchResult,
    UpdateProfileRequest,
)

logger = get_logger("brief.users")

public_router = APIRouter(prefix="/api/v1/users", tags=["users"])
internal_router = APIRouter(prefix="/internal", tags=["internal"])

DbSession = Annotated[Session, Depends(get_db_session)]


def _social(request: Request) -> SocialGraphClient:
    return request.app.state.social_graph


def _media(request: Request) -> MediaClient:
    return request.app.state.media


def _image_url(media_id: str | None) -> str | None:
    return f"/api/v1/media/{media_id}" if media_id else None


def _to_out(profile: Profile) -> ProfileOut:
    return ProfileOut(
        user_id=profile.user_id,
        username=profile.username,
        display_name=profile.display_name,
        bio=profile.bio or "",
        profile_image_id=profile.profile_image_id,
        profile_image_url=_image_url(profile.profile_image_id),
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def _counts(social: SocialGraphClient, user_id: int) -> tuple[int | None, int | None]:
    try:
        counts = social.counts(user_id)
        return counts.get("followers_count"), counts.get("following_count")
    except Exception:
        logger.warning("social_counts_unavailable", extra={"user_id": user_id})
        return None, None


def _to_meta(
    profile: Profile,
    viewer_id: int,
    social: SocialGraphClient,
    *,
    status: dict[str, bool] | None = None,
    include_counts: bool = True,
) -> ProfileMeta:
    is_self = profile.user_id == viewer_id
    if not is_self and status is None:
        status = social.status(viewer_id, profile.user_id)
    flags = status or {}
    followers, following = _counts(social, profile.user_id) if include_counts else (None, None)
    return ProfileMeta(
        **_to_out(profile).model_dump(),
        followers_count=followers,
        following_count=following,
        is_self=is_self,
        following=bool(flags.get("following", False)),
        followed_by=bool(flags.get("followed_by", False)),
        blocked_by_me=bool(flags.get("blocked_by_me", False)),
        blocked_me=bool(flags.get("blocked_me", False)),
    )


def _search_result(
    profile: Profile,
    viewer_id: int,
    status: dict[str, bool] | None = None,
) -> SearchResult:
    return SearchResult(
        user_id=profile.user_id,
        username=profile.username,
        display_name=profile.display_name,
        bio=profile.bio or "",
        profile_image_url=_image_url(profile.profile_image_id),
        following=bool((status or {}).get("following", False)),
        is_self=profile.user_id == viewer_id,
    )


@public_router.get("/me", response_model=ProfileMeta)
def get_me(request: Request, session: DbSession, principal: CurrentUser) -> ProfileMeta:
    profile = session.get(Profile, principal.user_id)
    if profile is None:
        raise AppError("PROFILE_NOT_FOUND", "Your profile is still being prepared. Please retry.", 404)
    return _to_meta(profile, principal.user_id, _social(request))


@public_router.patch("/me", response_model=ProfileMeta)
def update_me(
    payload: UpdateProfileRequest,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> ProfileMeta:
    profile = session.get(Profile, principal.user_id)
    if profile is None:
        raise AppError("PROFILE_NOT_FOUND", "Your profile is still being prepared. Please retry.", 404)

    data = payload.model_dump(exclude_unset=True)
    if "display_name" in data and data["display_name"] is not None:
        profile.display_name = data["display_name"]
    if "bio" in data and data["bio"] is not None:
        profile.bio = data["bio"]
    if "profile_image_id" in data:
        media_id = data["profile_image_id"]
        if media_id is None:
            profile.profile_image_id = None
        else:
            metadata = _media(request).metadata(media_id)
            if metadata is None:
                raise AppError("INVALID_MEDIA", "The selected image does not exist.", 400)
            if metadata.get("owner_id") != principal.user_id:
                raise AppError("INVALID_MEDIA", "You do not own this image.", 403)
            if metadata.get("purpose") != "AVATAR":
                raise AppError("INVALID_MEDIA", "This image was not uploaded as an avatar.", 400)
            if metadata.get("status") == "DELETED":
                raise AppError("INVALID_MEDIA", "This image has been removed.", 400)
            profile.profile_image_id = media_id

    enqueue_event(
        session,
        event_type="USER_UPDATED",
        entity_id=profile.user_id,
        payload={
            "user_id": profile.user_id,
            "username": profile.username,
            "display_name": profile.display_name,
            "bio": profile.bio,
            "profile_image_id": profile.profile_image_id,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return _to_meta(profile, principal.user_id, _social(request))


@public_router.get("/search", response_model=SearchResponse)
def search_users(
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    q: str = Query(min_length=1, max_length=60),
    limit: int = Query(default=20, ge=1, le=20),
) -> SearchResponse:
    query = q.strip()
    if not query:
        raise AppError("INVALID_QUERY", "Search query cannot be empty.", 400)
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    profiles = session.scalars(
        select(Profile)
        .where(
            or_(
                Profile.username.ilike(pattern, escape="\\"),
                Profile.display_name.ilike(pattern, escape="\\"),
            )
        )
        .order_by(Profile.username.asc())
        .limit(limit)
    ).all()
    if not profiles:
        return SearchResponse(items=[])

    statuses = _social(request).batch_status(principal.user_id, [p.user_id for p in profiles])
    items: list[SearchResult] = []
    for profile in profiles:
        status = statuses.get(str(profile.user_id), {})
        if status.get("blocked_by_me") or status.get("blocked_me"):
            continue
        items.append(_search_result(profile, principal.user_id, status))
    return SearchResponse(items=items)


@public_router.get("/suggestions", response_model=SearchResponse)
def suggestions(
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    limit: int = Query(default=4, ge=1, le=10),
) -> SearchResponse:
    social = _social(request)
    following = set(social.following_ids(principal.user_id))
    blocked = set(social.blocked_ids(principal.user_id))
    excluded = following | blocked | {principal.user_id}
    query = select(Profile).order_by(Profile.created_at.desc()).limit(limit)
    if excluded:
        query = query.where(Profile.user_id.not_in(excluded))
    profiles = session.scalars(query).all()
    return SearchResponse(items=[_search_result(p, principal.user_id) for p in profiles])


@public_router.get("/{user_id}", response_model=ProfileMeta)
def get_profile(
    user_id: int,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> ProfileMeta:
    profile = session.get(Profile, user_id)
    if profile is None:
        raise AppError("USER_NOT_FOUND", "User not found.", 404)
    if user_id == principal.user_id:
        return _to_meta(profile, principal.user_id, _social(request))
    status = _social(request).status(principal.user_id, user_id)
    if status.get("blocked_by_me") or status.get("blocked_me"):
        raise AppError("USER_NOT_FOUND", "User not found.", 404)
    return _to_meta(profile, principal.user_id, _social(request), status=status)


@internal_router.put("/profiles/{user_id}", response_model=ProfileOut)
def upsert_profile(
    user_id: int,
    payload: ProfileUpsertRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> ProfileOut:
    profile = session.get(Profile, user_id)
    if profile is None:
        profile = Profile(
            user_id=user_id,
            username=payload.username,
            display_name=payload.display_name,
            bio="",
        )
        session.add(profile)
    else:
        profile.username = payload.username
        profile.display_name = payload.display_name
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError("USERNAME_CONFLICT", "This username is already in use.", 409) from exc
    return _to_out(profile)


@internal_router.get("/profiles/{user_id}", response_model=ProfileOut)
def internal_profile(
    user_id: int,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> ProfileOut:
    profile = session.get(Profile, user_id)
    if profile is None:
        raise AppError("PROFILE_NOT_FOUND", "Profile not found.", 404)
    return _to_out(profile)


@internal_router.post("/profiles/batch", response_model=ProfileBatchResponse)
def internal_profiles_batch(
    payload: ProfileBatchRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> ProfileBatchResponse:
    rows = session.scalars(select(Profile).where(Profile.user_id.in_(payload.user_ids))).all()
    by_id = {row.user_id: row for row in rows}
    return ProfileBatchResponse(
        items=[_to_out(by_id[user_id]) for user_id in payload.user_ids if user_id in by_id]
    )
