from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from brief_common.schemas import BriefModel, UTCDateTime

ReportReason = Literal["SPAM", "HARASSMENT", "HATE", "VIOLENCE", "MISINFORMATION", "OTHER"]
ResolutionAction = Literal["HIDE", "RESTORE", "DISMISS"]


class PostSnapshot(BriefModel):
    post_id: int
    author_id: int
    body: str | None = None
    media_url: str | None = None
    created_at: UTCDateTime


class AuthorSummary(BriefModel):
    user_id: int
    username: str
    display_name: str
    profile_image_url: str | None = None


class CreateReportRequest(BriefModel):
    post_id: int = Field(ge=1)
    reason: ReportReason
    details: str = Field(default="", max_length=1000)

    @field_validator("details")
    @classmethod
    def _details(cls, value: str) -> str:
        return value.strip()


class ResolveReportRequest(BriefModel):
    action: ResolutionAction
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return value.strip()


class DirectActionRequest(BriefModel):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return value.strip()


class ReportOut(BriefModel):
    report_id: int
    reporter_id: int
    reporter: AuthorSummary | None = None
    post_id: int
    reason: str
    details: str
    status: str
    resolution: str | None = None
    resolved_by: int | None = None
    resolved_at: UTCDateTime | None = None
    post: PostSnapshot | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ReportListResponse(BriefModel):
    items: list[ReportOut]
    next_cursor: str | None = None


class ActionOut(BriefModel):
    action_id: int
    report_id: int | None = None
    post_id: int
    actor_id: int
    actor: AuthorSummary | None = None
    action: str
    reason: str
    created_at: UTCDateTime


class ActionListResponse(BriefModel):
    items: list[ActionOut]
    next_cursor: str | None = None
