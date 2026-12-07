"""Password hashing, JWT access tokens and authorization dependencies."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Annotated, Callable

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, Header, Request

from .config import BaseServiceSettings
from .errors import AppError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)
_DUMMY_HASH = _hasher.hash("brief-dummy-password-not-used")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Verify a password without revealing whether the account exists."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: int,
    username: str,
    role: str,
    settings: BaseServiceSettings,
) -> tuple[str, datetime, int]:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.access_token_ttl_seconds)
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    return token, expires_at, settings.access_token_ttl_seconds


@dataclass(frozen=True)
class Principal:
    user_id: int
    username: str
    role: str
    token_id: str

    @property
    def is_moderator(self) -> bool:
        return self.role in {"MODERATOR", "ADMIN"}


def decode_access_token(token: str, settings: BaseServiceSettings) -> Principal:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError("TOKEN_EXPIRED", "Your session has expired. Please sign in again.", 401) from exc
    except jwt.PyJWTError as exc:
        raise AppError("INVALID_TOKEN", "The access token is invalid.", 401) from exc

    if payload.get("type") != "access":
        raise AppError("INVALID_TOKEN", "The access token is invalid.", 401)
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("INVALID_TOKEN", "The access token is invalid.", 401) from exc
    return Principal(
        user_id=user_id,
        username=str(payload.get("username", "")),
        role=str(payload.get("role", "USER")),
        token_id=str(payload.get("jti", "")),
    )


def _bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AppError("UNAUTHORIZED", "Authentication is required.", 401)
    return token.strip()


def current_user(request: Request) -> Principal:
    settings: BaseServiceSettings = request.app.state.settings
    return decode_access_token(_bearer_token(request), settings)


def optional_user(request: Request) -> Principal | None:
    header = request.headers.get("authorization", "")
    if not header:
        return None
    try:
        return current_user(request)
    except AppError:
        return None


CurrentUser = Annotated[Principal, Depends(current_user)]
OptionalUser = Annotated[Principal | None, Depends(optional_user)]


def require_roles(*roles: str) -> Callable[[Principal], Principal]:
    allowed = set(roles)

    def _dependency(principal: CurrentUser) -> Principal:
        if principal.role not in allowed:
            raise AppError("FORBIDDEN", "You do not have permission to perform this action.", 403)
        return principal

    return _dependency


def require_internal_token(settings: BaseServiceSettings) -> Callable[[str | None], None]:
    def _dependency(x_internal_token: Annotated[str | None, Header(alias="X-Internal-Token")] = None) -> None:
        if not x_internal_token or not hmac.compare_digest(x_internal_token, settings.internal_token):
            raise AppError("FORBIDDEN", "Internal service authentication failed.", 403)

    return _dependency
