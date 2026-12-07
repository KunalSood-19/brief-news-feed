from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from brief_common.db import get_db_session
from brief_common.errors import AppError
from brief_common.events import enqueue_event
from brief_common.models import utcnow
from brief_common.security import (
    CurrentUser,
    Principal,
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    require_internal_token,
    verify_password,
)

from .clients import UserServiceClient
from .config import Settings, settings
from .mailer import send_email
from .models import AuthUser, EmailToken, OutboxEvent, RefreshToken
from .schemas import (
    AccountInfo,
    AuthResponse,
    EmailRequest,
    InternalUser,
    LoginRequest,
    MessageResponse,
    PasswordResetRequest,
    RegisterRequest,
    RegisterResult,
    SessionInfo,
    TokenRequest,
    UserSummary,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
internal_router = APIRouter(prefix="/internal", tags=["internal"])

DbSession = Annotated[Session, Depends(get_db_session)]


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _user_service(request: Request) -> UserServiceClient:
    return request.app.state.user_service


def require_csrf(request: Request) -> None:
    """Cookie-authenticated endpoints require a non-simple custom header."""
    if request.headers.get("x-requested-with", "").lower() != "brief":
        raise AppError("CSRF_REQUIRED", "This request is missing the required CSRF header.", 403)


def _set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        max_age=settings.refresh_token_ttl_days * 24 * 3600,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path="/api/v1/auth",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )


def _issue_refresh_token(session: Session, user: AuthUser, request: Request, settings: Settings) -> str:
    raw = generate_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.user_id,
            token_hash=hash_refresh_token(raw),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_ttl_days),
            user_agent=(request.headers.get("user-agent") or "")[:255] or None,
        )
    )
    return raw


def _auth_response(user: AuthUser, settings: Settings) -> AuthResponse:
    access_token, _, expires_in = create_access_token(
        user_id=user.user_id,
        username=user.username,
        role=user.role,
        settings=settings,
    )
    return AuthResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=UserSummary(user_id=user.user_id, username=user.username, role=user.role),
    )


def _revoke_all(session: Session, user_id: int) -> None:
    now = utcnow()
    for token in session.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
    ).all():
        token.revoked_at = now


MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


def _issue_email_token(
    session: Session,
    user: AuthUser,
    purpose: str,
    ttl: timedelta,
) -> str:
    """Create a single-use token, invalidating older unused tokens of the same kind."""
    now = utcnow()
    for old in session.scalars(
        select(EmailToken).where(
            EmailToken.user_id == user.user_id,
            EmailToken.purpose == purpose,
            EmailToken.consumed_at.is_(None),
        )
    ).all():
        old.consumed_at = now
    raw = generate_refresh_token()
    session.add(
        EmailToken(
            user_id=user.user_id,
            token_hash=hash_refresh_token(raw),
            purpose=purpose,
            expires_at=now + ttl,
        )
    )
    return raw


def _consume_email_token(session: Session, raw: str, purpose: str) -> EmailToken:
    token = session.scalar(
        select(EmailToken)
        .where(EmailToken.token_hash == hash_refresh_token(raw))
        .with_for_update()
    )
    if token is None or token.purpose != purpose:
        raise AppError("INVALID_TOKEN", "This link is not valid.", 400)
    if token.consumed_at is not None:
        raise AppError("TOKEN_ALREADY_USED", "This link has already been used.", 400)
    if token.expires_at <= utcnow():
        raise AppError("TOKEN_EXPIRED", "This link has expired. Request a new one.", 400)
    token.consumed_at = utcnow()
    return token


def _send_verification_email(settings: Settings, user: AuthUser, raw: str) -> None:
    link = f"{settings.public_base_url.rstrip('/')}/verify-email?token={raw}"
    send_email(
        settings,
        to=user.email,
        subject="Verify your Brief email",
        text=(
            f"Welcome to Brief, {user.username}.\n\n"
            f"Confirm your email address:\n{link}\n\n"
            f"This link expires in {settings.verification_token_ttl_hours} hours. "
            "If you did not create an account, you can ignore this message.\n"
        ),
    )


def _send_password_reset_email(settings: Settings, user: AuthUser, raw: str) -> None:
    link = f"{settings.public_base_url.rstrip('/')}/reset-password?token={raw}"
    send_email(
        settings,
        to=user.email,
        subject="Reset your Brief password",
        text=(
            f"Use this link to choose a new password for {user.username}:\n{link}\n\n"
            f"This link expires in {settings.password_reset_token_ttl_minutes} minutes. "
            "If you did not request a reset, no action is needed.\n"
        ),
    )


def _send_quietly(sender, *args) -> None:
    """Mail failures are logged by the mailer; they must not fail the request."""
    try:
        sender(*args)
    except Exception:
        return


@router.post("/register", response_model=RegisterResult, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> RegisterResult:
    settings = _settings(request)
    email = str(payload.email).lower()
    existing = session.scalar(
        select(AuthUser).where(or_(AuthUser.email == email, AuthUser.username == payload.username))
    )
    if existing is not None:
        if existing.email == email:
            raise AppError("EMAIL_TAKEN", "An account with this email already exists.", 409)
        raise AppError("USERNAME_TAKEN", "This username is already taken.", 409)

    requires_verification = settings.require_email_verification
    user = AuthUser(
        email=email,
        username=payload.username,
        password_hash=hash_password(payload.password),
        role="USER",
        account_status="ACTIVE",
        email_verified=not requires_verification,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise AppError("ACCOUNT_CONFLICT", "The email or username is already registered.", 409) from exc

    # Saga-lite: provision the profile before committing credentials. The call
    # is idempotent; a failed call rolls the registration back.
    try:
        _user_service(request).ensure_profile(user.user_id, user.username, payload.display_name)
    except Exception:
        session.rollback()
        raise

    enqueue_event(
        session,
        event_type="USER_CREATED",
        entity_id=user.user_id,
        payload={
            "user_id": user.user_id,
            "username": user.username,
            "display_name": payload.display_name,
            "role": user.role,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )

    if requires_verification:
        raw_verification = _issue_email_token(
            session,
            user,
            "VERIFY",
            timedelta(hours=settings.verification_token_ttl_hours),
        )
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise AppError("ACCOUNT_CONFLICT", "The email or username is already registered.", 409) from exc
        _send_quietly(_send_verification_email, settings, user, raw_verification)
        return RegisterResult(status="verification_required", email=email)

    raw_refresh = _issue_refresh_token(session, user, request, settings)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError("ACCOUNT_CONFLICT", "The email or username is already registered.", 409) from exc

    _set_refresh_cookie(response, raw_refresh, settings)
    auth = _auth_response(user, settings)
    return RegisterResult(
        status="authenticated",
        email=email,
        access_token=auth.access_token,
        expires_in=auth.expires_in,
        user=auth.user,
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> AuthResponse:
    settings = _settings(request)
    identifier = payload.identifier.strip().lower()
    user = session.scalar(
        select(AuthUser).where(or_(AuthUser.email == identifier, AuthUser.username == identifier))
    )

    now = utcnow()
    if user is not None and user.locked_until is not None and user.locked_until > now:
        retry_after = max(1, int((user.locked_until - now).total_seconds()))
        raise AppError(
            "ACCOUNT_LOCKED",
            "Too many failed sign-in attempts. Try again later.",
            429,
            {"retry_after_seconds": retry_after},
        )

    if user is None or not verify_password(payload.password, user.password_hash if user else None):
        if user is not None:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= MAX_FAILED_LOGINS:
                user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
                user.failed_login_attempts = 0
            session.commit()
        raise AppError("INVALID_CREDENTIALS", "Email/username or password is incorrect.", 401)
    if user.account_status != "ACTIVE":
        raise AppError("ACCOUNT_DISABLED", "This account is not active.", 403)
    if settings.require_email_verification and not user.email_verified:
        raise AppError(
            "EMAIL_NOT_VERIFIED",
            "Confirm your email address before signing in.",
            403,
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    # Opportunistic cleanup of this user's expired sessions.
    session.execute(
        delete(RefreshToken).where(
            RefreshToken.user_id == user.user_id,
            RefreshToken.expires_at < utcnow(),
        )
    )
    raw_refresh = _issue_refresh_token(session, user, request, settings)
    session.commit()
    _set_refresh_cookie(response, raw_refresh, settings)
    return _auth_response(user, settings)


@router.post("/verify-email", response_model=AuthResponse)
def verify_email(
    payload: TokenRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> AuthResponse:
    settings = _settings(request)
    token = _consume_email_token(session, payload.token, "VERIFY")
    user = session.get(AuthUser, token.user_id)
    if user is None or user.account_status != "ACTIVE":
        raise AppError("USER_NOT_FOUND", "Account not found.", 404)
    user.email_verified = True
    user.failed_login_attempts = 0
    user.locked_until = None
    raw_refresh = _issue_refresh_token(session, user, request, settings)
    session.commit()
    _set_refresh_cookie(response, raw_refresh, settings)
    return _auth_response(user, settings)


@router.post("/resend-verification", response_model=MessageResponse, status_code=202)
def resend_verification(
    payload: EmailRequest,
    request: Request,
    session: DbSession,
) -> MessageResponse:
    settings = _settings(request)
    generic = MessageResponse(
        message="If this account needs verification, a new link has been sent."
    )
    if not settings.require_email_verification:
        return generic
    user = session.scalar(
        select(AuthUser).where(AuthUser.email == str(payload.email).lower())
    )
    if user is None or user.email_verified or user.account_status != "ACTIVE":
        return generic
    raw = _issue_email_token(
        session,
        user,
        "VERIFY",
        timedelta(hours=settings.verification_token_ttl_hours),
    )
    session.commit()
    _send_quietly(_send_verification_email, settings, user, raw)
    return generic


@router.post("/forgot-password", response_model=MessageResponse, status_code=202)
def forgot_password(
    payload: EmailRequest,
    request: Request,
    session: DbSession,
) -> MessageResponse:
    settings = _settings(request)
    generic = MessageResponse(
        message="If an account exists for this email, a reset link has been sent."
    )
    user = session.scalar(
        select(AuthUser).where(AuthUser.email == str(payload.email).lower())
    )
    if user is None or user.account_status != "ACTIVE":
        return generic
    raw = _issue_email_token(
        session,
        user,
        "RESET",
        timedelta(minutes=settings.password_reset_token_ttl_minutes),
    )
    session.commit()
    _send_quietly(_send_password_reset_email, settings, user, raw)
    return generic


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: PasswordResetRequest,
    session: DbSession,
) -> MessageResponse:
    token = _consume_email_token(session, payload.token, "RESET")
    user = session.get(AuthUser, token.user_id)
    if user is None or user.account_status != "ACTIVE":
        raise AppError("USER_NOT_FOUND", "Account not found.", 404)
    user.password_hash = hash_password(payload.password)
    user.email_verified = True
    user.failed_login_attempts = 0
    user.locked_until = None
    _revoke_all(session, user.user_id)
    session.commit()
    return MessageResponse(message="Your password has been updated. Sign in again.")


@router.post("/refresh", response_model=AuthResponse, dependencies=[Depends(require_csrf)])
def refresh(request: Request, response: Response, session: DbSession) -> AuthResponse:
    settings = _settings(request)
    raw_token = request.cookies.get(settings.refresh_cookie_name)
    if not raw_token:
        raise AppError("INVALID_REFRESH_TOKEN", "No refresh session was found.", 401)

    token_hash = hash_refresh_token(raw_token)
    token = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )
    if token is None:
        raise AppError("INVALID_REFRESH_TOKEN", "The refresh session is invalid.", 401)

    if token.revoked_at is not None:
        if token.replaced_by_token_hash:
            # A rotated token was replayed. Assume compromise and end all sessions.
            _revoke_all(session, token.user_id)
            session.commit()
            _clear_refresh_cookie(response, settings)
            raise AppError(
                "REFRESH_TOKEN_REUSE",
                "This session was already rotated. All sessions have been signed out.",
                401,
            )
        raise AppError("INVALID_REFRESH_TOKEN", "The refresh session has been revoked.", 401)

    if token.expires_at <= utcnow():
        raise AppError("REFRESH_TOKEN_EXPIRED", "Your session has expired. Please sign in again.", 401)

    user = session.get(AuthUser, token.user_id)
    if user is None or user.account_status != "ACTIVE":
        raise AppError("ACCOUNT_DISABLED", "This account is not active.", 403)

    new_raw = generate_refresh_token()
    new_hash = hash_refresh_token(new_raw)
    session.add(
        RefreshToken(
            user_id=user.user_id,
            token_hash=new_hash,
            expires_at=utcnow() + timedelta(days=settings.refresh_token_ttl_days),
            user_agent=(request.headers.get("user-agent") or "")[:255] or None,
        )
    )
    token.revoked_at = utcnow()
    token.replaced_by_token_hash = new_hash
    session.commit()

    _set_refresh_cookie(response, new_raw, settings)
    return _auth_response(user, settings)


@router.post("/logout", status_code=204, dependencies=[Depends(require_csrf)])
def logout(request: Request, response: Response, session: DbSession) -> Response:
    settings = _settings(request)
    raw_token = request.cookies.get(settings.refresh_cookie_name)
    if raw_token:
        token = session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        )
        if token is not None and token.revoked_at is None:
            token.revoked_at = utcnow()
            session.commit()
    _clear_refresh_cookie(response, settings)
    response.status_code = 204
    return response


@router.post("/logout-all", status_code=204)
def logout_all(
    request: Request,
    response: Response,
    session: DbSession,
    principal: CurrentUser,
) -> Response:
    _revoke_all(session, principal.user_id)
    session.commit()
    _clear_refresh_cookie(response, _settings(request))
    response.status_code = 204
    return response


@router.get("/me", response_model=AccountInfo)
def me(session: DbSession, principal: CurrentUser) -> AccountInfo:
    user = session.get(AuthUser, principal.user_id)
    if user is None:
        raise AppError("USER_NOT_FOUND", "Account not found.", 404)
    return AccountInfo(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        role=user.role,
        account_status=user.account_status,
        email_verified=user.email_verified,
        created_at=user.created_at,
    )


@router.get("/sessions", response_model=list[SessionInfo])
def sessions(request: Request, session: DbSession, principal: CurrentUser) -> list[SessionInfo]:
    settings = _settings(request)
    raw_token = request.cookies.get(settings.refresh_cookie_name)
    current_hash = hash_refresh_token(raw_token) if raw_token else None
    rows = session.scalars(
        select(RefreshToken)
        .where(
            RefreshToken.user_id == principal.user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > utcnow(),
        )
        .order_by(RefreshToken.created_at.desc())
    ).all()
    return [
        SessionInfo(
            token_id=row.token_id,
            created_at=row.created_at,
            expires_at=row.expires_at,
            user_agent=row.user_agent,
            current=current_hash is not None and row.token_hash == current_hash,
        )
        for row in rows
    ]


@router.delete("/sessions/{token_id}", status_code=204)
def revoke_session(
    token_id: int,
    session: DbSession,
    principal: CurrentUser,
) -> Response:
    token = session.get(RefreshToken, token_id)
    if token is None or token.user_id != principal.user_id:
        raise AppError("SESSION_NOT_FOUND", "Session not found.", 404)
    if token.revoked_at is None:
        token.revoked_at = utcnow()
        session.commit()
    return Response(status_code=204)


@internal_router.get("/users/{user_id}", response_model=InternalUser)
def internal_user(
    user_id: int,
    request: Request,
    session: DbSession,
    _: None = Depends(require_internal_token(settings)),
) -> InternalUser:
    user = session.get(AuthUser, user_id)
    if user is None:
        raise AppError("USER_NOT_FOUND", "Account not found.", 404)
    return InternalUser(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        role=user.role,
        account_status=user.account_status,
        email_verified=user.email_verified,
    )
