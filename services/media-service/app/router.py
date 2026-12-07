from __future__ import annotations

import io
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from brief_common.db import get_db_session
from brief_common.errors import AppError
from brief_common.events import enqueue_event
from brief_common.logging import get_logger
from brief_common.security import CurrentUser, OptionalUser, require_internal_token

from .clients import PostServiceClient
from .config import settings
from .models import Media, OutboxEvent
from .scanner import VirusScanner
from .schemas import AttachRequest, DetachRequest, MediaOut
from .storage import Storage

logger = get_logger("brief.media")

router = APIRouter(prefix="/api/v1/media", tags=["media"])
internal_router = APIRouter(prefix="/internal/media", tags=["internal"])
DbSession = Annotated[Session, Depends(get_db_session)]

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def _storage(request: Request) -> Storage:
    return request.app.state.storage


def _posts(request: Request) -> PostServiceClient:
    return request.app.state.posts


def _scanner(request: Request) -> VirusScanner:
    return request.app.state.scanner


def _to_out(media: Media) -> MediaOut:
    return MediaOut(
        media_id=media.media_id,
        owner_id=media.owner_id,
        purpose=media.purpose,
        status=media.status,
        post_id=media.post_id,
        width=media.width,
        height=media.height,
        size_bytes=media.size_bytes,
        content_type=media.content_type,
        url=f"/api/v1/media/{media.media_id}",
        created_at=media.created_at,
        updated_at=media.updated_at,
    )


def _process_image(data: bytes, purpose: str) -> tuple[bytes, int, int]:
    if not data:
        raise AppError("EMPTY_FILE", "The uploaded file is empty.", 422)
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED_FORMATS:
            raise AppError(
                "UNSUPPORTED_IMAGE",
                "Only JPEG, PNG and WebP images are supported.",
                415,
            )
        if image.width * image.height > settings.max_image_pixels:
            raise AppError(
                "IMAGE_TOO_LARGE",
                "The image resolution is too large.",
                422,
            )
        if image.mode in {"RGBA", "LA"} or (
            image.mode == "P" and "transparency" in image.info
        ):
            image = image.convert("RGBA")
        else:
            image = image.convert("RGB")

        if purpose == "AVATAR":
            image = ImageOps.fit(
                image,
                (settings.avatar_dimension, settings.avatar_dimension),
                method=Image.Resampling.LANCZOS,
            )
        else:
            image.thumbnail(
                (settings.max_image_dimension, settings.max_image_dimension),
                Image.Resampling.LANCZOS,
            )

        output = io.BytesIO()
        image.save(
            output,
            format="WEBP",
            quality=settings.webp_quality,
            method=6,
        )
        return output.getvalue(), image.width, image.height
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppError(
            "INVALID_IMAGE",
            "The uploaded file is not a valid image.",
            422,
        ) from exc


@router.post("", response_model=MediaOut, status_code=201)
async def upload_media(
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    file: Annotated[UploadFile, File()],
    purpose: Annotated[Literal["POST", "AVATAR"], Form()] = "POST",
) -> MediaOut:
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise AppError(
            "FILE_TOO_LARGE",
            f"Images must be at most {settings.max_upload_bytes // (1024 * 1024)} MB.",
            413,
        )
    await run_in_threadpool(_scanner(request).scan, data)
    encoded, width, height = _process_image(data, purpose)
    media_id = str(uuid.uuid4())
    storage_key = f"media/{media_id}.webp"
    storage = _storage(request)
    storage.put(storage_key, encoded, "image/webp")

    media = Media(
        media_id=media_id,
        owner_id=principal.user_id,
        purpose=purpose,
        status="READY",
        content_type="image/webp",
        width=width,
        height=height,
        size_bytes=len(encoded),
        storage_key=storage_key,
    )
    session.add(media)
    enqueue_event(
        session,
        event_type="MEDIA_UPLOADED",
        entity_id=media_id,
        payload={
            "media_id": media_id,
            "owner_id": principal.user_id,
            "purpose": purpose,
            "width": width,
            "height": height,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    try:
        session.commit()
    except Exception:
        session.rollback()
        storage.delete(storage_key)
        raise
    return _to_out(media)


@router.get("/{media_id}")
def get_media(
    media_id: str,
    request: Request,
    session: DbSession,
    principal: OptionalUser,
) -> Response:
    media = session.get(Media, media_id)
    if media is None or media.status == "DELETED":
        raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)

    viewer_id = principal.user_id if principal else None
    if media.purpose == "POST":
        if media.post_id is None:
            if viewer_id != media.owner_id:
                raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)
        elif viewer_id is None:
            post = _posts(request).get_post(media.post_id)
            if post is None or post.get("status") != "ACTIVE":
                raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)
        elif viewer_id != media.owner_id:
            visibility = _posts(request).visibility(media.post_id, viewer_id)
            if not visibility.get("visible"):
                raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)

    try:
        data = _storage(request).get(media.storage_key)
    except FileNotFoundError as exc:
        raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404) from exc

    cache_control = (
        "public, max-age=31536000, immutable"
        if media.purpose == "AVATAR"
        else "private, max-age=300"
    )
    etag = f'"{media.media_id}"'
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": cache_control})
    return Response(
        content=data,
        media_type=media.content_type,
        headers={"ETag": etag, "Cache-Control": cache_control},
    )


@router.delete("/{media_id}", status_code=204)
def delete_media(
    media_id: str,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> Response:
    media = session.get(Media, media_id)
    if media is None or media.status == "DELETED":
        raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)
    if media.owner_id != principal.user_id:
        raise AppError("FORBIDDEN", "You can only delete your own images.", 403)
    if media.post_id is not None:
        raise AppError(
            "MEDIA_ATTACHED",
            "This image is attached to a post and cannot be deleted.",
            409,
        )
    media.status = "DELETED"
    enqueue_event(
        session,
        event_type="MEDIA_DELETED",
        entity_id=media.media_id,
        payload={"media_id": media.media_id, "owner_id": media.owner_id},
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    _storage(request).delete(media.storage_key)
    return Response(status_code=204)


@internal_router.get("/{media_id}", response_model=MediaOut)
def internal_media(
    media_id: str,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> MediaOut:
    media = session.get(Media, media_id)
    if media is None or media.status == "DELETED":
        raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)
    return _to_out(media)


@internal_router.post("/{media_id}/attach", response_model=MediaOut)
def attach_media(
    media_id: str,
    payload: AttachRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> MediaOut:
    media = session.get(Media, media_id)
    if media is None or media.status == "DELETED":
        raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)
    if media.owner_id != payload.owner_id:
        raise AppError("INVALID_MEDIA", "You do not own this image.", 403)
    if media.purpose != "POST":
        raise AppError("INVALID_MEDIA", "This image was not uploaded for a post.", 400)
    if media.post_id is not None and media.post_id != payload.post_id:
        raise AppError(
            "MEDIA_ALREADY_USED",
            "This image is already attached to another post.",
            409,
        )
    if media.post_id is None:
        media.post_id = payload.post_id
        session.commit()
    return _to_out(media)


@internal_router.post("/{media_id}/detach", response_model=MediaOut)
def detach_media(
    media_id: str,
    payload: DetachRequest,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> MediaOut:
    media = session.get(Media, media_id)
    if media is None or media.status == "DELETED":
        raise AppError("MEDIA_NOT_FOUND", "Image not found.", 404)
    if media.post_id == payload.post_id:
        media.post_id = None
        session.commit()
    return _to_out(media)
