"""Opaque, tamper-evident cursor pagination helpers."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any

from .errors import AppError

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50


def clamp_limit(limit: int | None, default: int = DEFAULT_PAGE_SIZE, maximum: int = MAX_PAGE_SIZE) -> int:
    if limit is None:
        return default
    if limit < 1:
        raise AppError("INVALID_LIMIT", "limit must be at least 1.", 422)
    if limit > maximum:
        raise AppError("INVALID_LIMIT", f"limit must not exceed {maximum}.", 422)
    return limit


def _sign(secret: str, payload: bytes) -> str:
    key = hmac.new(secret.encode("utf-8"), b"brief-cursor-v1", hashlib.sha256).digest()
    return base64.urlsafe_b64encode(hmac.new(key, payload, hashlib.sha256).digest()).rstrip(b"=").decode()


def encode_cursor(data: dict[str, Any], secret: str) -> str:
    payload = json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = base64.urlsafe_b64encode(payload).rstrip(b"=").decode()
    return f"{encoded}.{_sign(secret, payload)}"


def decode_cursor(cursor: str | None, secret: str) -> dict[str, Any] | None:
    if not cursor:
        return None
    try:
        encoded, signature = cursor.split(".", 1)
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = base64.urlsafe_b64decode(padded.encode())
        if not hmac.compare_digest(signature, _sign(secret, payload)):
            raise ValueError("bad signature")
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("bad payload")
        return data
    except (ValueError, TypeError, KeyError, binascii.Error, json.JSONDecodeError) as exc:
        raise AppError("INVALID_CURSOR", "The pagination cursor is invalid.", 400) from exc


def parse_cursor_datetime(value: Any, field: str = "created_at") -> datetime:
    if not isinstance(value, str):
        raise AppError("INVALID_CURSOR", "The pagination cursor is invalid.", 400)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("INVALID_CURSOR", "The pagination cursor is invalid.", 400) from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def parse_cursor_int(value: Any, field: str = "post_id") -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise AppError("INVALID_CURSOR", "The pagination cursor is invalid.", 400) from exc
    if parsed < 0:
        raise AppError("INVALID_CURSOR", "The pagination cursor is invalid.", 400)
    return parsed


def cursor_time(value: datetime) -> str:
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.isoformat(timespec="microseconds")
