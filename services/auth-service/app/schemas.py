from __future__ import annotations

import re
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from brief_common.schemas import BriefModel, UTCDateTime

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,30}$")
COMMON_PASSWORDS = {
    "password123",
    "password1234",
    "1234567890",
    "qwerty12345",
    "letmein12345",
    "briefbrief1",
}


def validate_password(value: str) -> str:
    """Shared password policy for registration and reset."""
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValueError("Password must contain at least one letter and one number.")
    if value.lower() in COMMON_PASSWORDS:
        raise ValueError("This password is too common.")
    return value


class RegisterRequest(BriefModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=30)
    display_name: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("username")
    @classmethod
    def _username(cls, value: str) -> str:
        value = value.strip().lower()
        if not USERNAME_RE.match(value):
            raise ValueError("Username must be 3–30 characters using letters, numbers or underscores.")
        return value

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Display name is required.")
        return value

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return validate_password(value)


class LoginRequest(BriefModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BriefModel):
    user_id: int
    username: str
    role: str


class AuthResponse(BriefModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary


class RegisterResult(BriefModel):
    """Registration either signs the caller in or asks for email verification."""

    status: Literal["authenticated", "verification_required"]
    email: EmailStr
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    user: UserSummary | None = None


class TokenRequest(BriefModel):
    token: str = Field(min_length=16, max_length=512)


class EmailRequest(BriefModel):
    email: EmailStr


class PasswordResetRequest(BriefModel):
    token: str = Field(min_length=16, max_length=512)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return validate_password(value)


class MessageResponse(BriefModel):
    message: str


class SessionInfo(BriefModel):
    token_id: int
    created_at: UTCDateTime
    expires_at: UTCDateTime
    user_agent: str | None = None
    current: bool = False


class InternalUser(BriefModel):
    user_id: int
    username: str
    email: EmailStr
    role: str
    account_status: str
    email_verified: bool = False


class AccountInfo(BriefModel):
    user_id: int
    username: str
    email: EmailStr
    role: str
    account_status: str
    email_verified: bool
    created_at: UTCDateTime
