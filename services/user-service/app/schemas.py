from __future__ import annotations

import re

from pydantic import Field, field_validator, model_validator

from brief_common.schemas import BriefModel, UTCDateTime

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,30}$")


class ProfileOut(BriefModel):
    user_id: int
    username: str
    display_name: str
    bio: str
    profile_image_id: str | None = None
    profile_image_url: str | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ProfileMeta(ProfileOut):
    followers_count: int | None = None
    following_count: int | None = None
    is_self: bool = False
    following: bool = False
    followed_by: bool = False
    blocked_by_me: bool = False
    blocked_me: bool = False


class SearchResult(BriefModel):
    user_id: int
    username: str
    display_name: str
    bio: str
    profile_image_url: str | None = None
    following: bool = False
    is_self: bool = False


class SearchResponse(BriefModel):
    items: list[SearchResult]


class UpdateProfileRequest(BriefModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    bio: str | None = Field(default=None, max_length=280)
    profile_image_id: str | None = None

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        if not value:
            raise ValueError("Display name is required.")
        return value

    @field_validator("bio")
    @classmethod
    def _bio(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @model_validator(mode="after")
    def _at_least_one(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one profile field to update.")
        return self


class ProfileUpsertRequest(BriefModel):
    username: str = Field(min_length=3, max_length=30)
    display_name: str = Field(min_length=1, max_length=60)

    @field_validator("username")
    @classmethod
    def _username(cls, value: str) -> str:
        value = value.strip().lower()
        if not USERNAME_RE.match(value):
            raise ValueError("Invalid username.")
        return value

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Display name is required.")
        return value


class ProfileBatchRequest(BriefModel):
    user_ids: list[int] = Field(min_length=1, max_length=100)


class ProfileBatchResponse(BriefModel):
    items: list[ProfileOut]
