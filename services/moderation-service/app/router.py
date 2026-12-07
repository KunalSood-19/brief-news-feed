from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from brief_common.db import get_db_session
from brief_common.errors import AppError
from brief_common.events import enqueue_event
from brief_common.logging import get_logger
from brief_common.models import utcnow
from brief_common.pagination import (
    clamp_limit,
    cursor_time,
    decode_cursor,
    encode_cursor,
    parse_cursor_datetime,
    parse_cursor_int,
)
from brief_common.security import CurrentUser, Principal, require_roles

from .clients import PostServiceClient, UserServiceClient
from .config import settings
from .models import ModerationAction, OutboxEvent, Report
from .schemas import (
    ActionListResponse,
    ActionOut,
    AuthorSummary,
    CreateReportRequest,
    DirectActionRequest,
    PostSnapshot,
    ReportListResponse,
    ReportOut,
    ResolveReportRequest,
)

logger = get_logger("brief.moderation")

router = APIRouter(prefix="/api/v1", tags=["moderation"])
DbSession = Annotated[Session, Depends(get_db_session)]
Moderator = Annotated[Principal, Depends(require_roles("MODERATOR", "ADMIN"))]


def _posts(request: Request) -> PostServiceClient:
    return request.app.state.posts


def _users(request: Request) -> UserServiceClient:
    return request.app.state.users


def _snapshot(post: dict) -> PostSnapshot:
    return PostSnapshot(
        post_id=int(post["post_id"]),
        author_id=int(post["author_id"]),
        body=post.get("body"),
        media_url=post.get("media_url"),
        created_at=post["created_at"],
    )


def _author_summaries(
    users: UserServiceClient, author_ids: list[int]
) -> dict[int, AuthorSummary]:
    try:
        profiles = users.batch(author_ids)
    except Exception:
        logger.warning("moderation_author_hydration_degraded")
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


def _report_out(report: Report, reporter: AuthorSummary | None = None) -> ReportOut:
    snapshot = (
        PostSnapshot(**report.post_snapshot) if report.post_snapshot else None
    )
    return ReportOut(
        report_id=report.report_id,
        reporter_id=report.reporter_id,
        reporter=reporter,
        post_id=report.post_id,
        reason=report.reason,
        details=report.details,
        status=report.status,
        resolution=report.resolution,
        resolved_by=report.resolved_by,
        resolved_at=report.resolved_at,
        post=snapshot,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _action_out(action: ModerationAction, actor: AuthorSummary | None = None) -> ActionOut:
    return ActionOut(
        action_id=action.action_id,
        report_id=action.report_id,
        post_id=action.post_id,
        actor_id=action.actor_id,
        actor=actor,
        action=action.action,
        reason=action.reason,
        created_at=action.created_at,
    )


@router.post("/reports", response_model=ReportOut, status_code=201)
def create_report(
    payload: CreateReportRequest,
    request: Request,
    response: Response,
    session: DbSession,
    principal: CurrentUser,
) -> ReportOut:
    visibility = _posts(request).visibility(payload.post_id, principal.user_id)
    if not visibility.get("visible") or not visibility.get("post"):
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)

    existing = session.scalar(
        select(Report).where(
            Report.reporter_id == principal.user_id,
            Report.post_id == payload.post_id,
            Report.status == "PENDING",
        )
    )
    reporter = _author_summaries(_users(request), [principal.user_id]).get(principal.user_id)
    if existing is not None:
        response.status_code = 200
        response.headers["X-Idempotent-Replay"] = "true"
        return _report_out(existing, reporter)

    report = Report(
        reporter_id=principal.user_id,
        post_id=payload.post_id,
        reason=payload.reason,
        details=payload.details,
        status="PENDING",
        post_snapshot=_snapshot(visibility["post"]).model_dump(mode="json"),
    )
    session.add(report)
    session.flush()
    enqueue_event(
        session,
        event_type="REPORT_CREATED",
        entity_id=report.report_id,
        payload={
            "report_id": report.report_id,
            "reporter_id": report.reporter_id,
            "post_id": report.post_id,
            "reason": report.reason,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    return _report_out(report, reporter)


@router.get("/moderation/reports", response_model=ReportListResponse)
def list_reports(
    request: Request,
    session: DbSession,
    moderator: Moderator,
    status: Literal["PENDING", "RESOLVED", "DISMISSED", "ALL"] = "PENDING",
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> ReportListResponse:
    limit = clamp_limit(limit)
    query = select(Report)
    if status != "ALL":
        query = query.where(Report.status == status)
    cursor_data = decode_cursor(cursor, settings.effective_cursor_secret)
    if cursor_data:
        query = query.where(
            tuple_(Report.created_at, Report.report_id)
            < tuple_(
                parse_cursor_datetime(cursor_data.get("created_at")),
                parse_cursor_int(cursor_data.get("report_id")),
            )
        )
    rows = session.scalars(
        query.order_by(Report.created_at.desc(), Report.report_id.desc()).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            {"created_at": cursor_time(rows[-1].created_at), "report_id": rows[-1].report_id},
            settings.effective_cursor_secret,
        )
        if has_more and rows
        else None
    )
    reporters = _author_summaries(
        _users(request), list(dict.fromkeys(row.reporter_id for row in rows))
    )
    return ReportListResponse(
        items=[_report_out(row, reporters.get(row.reporter_id)) for row in rows],
        next_cursor=next_cursor,
    )


@router.post("/moderation/reports/{report_id}/resolve", response_model=ReportOut)
def resolve_report(
    report_id: int,
    payload: ResolveReportRequest,
    request: Request,
    session: DbSession,
    moderator: Moderator,
) -> ReportOut:
    report = session.get(Report, report_id)
    if report is None:
        raise AppError("REPORT_NOT_FOUND", "Report not found.", 404)
    if report.status != "PENDING":
        raise AppError("REPORT_ALREADY_RESOLVED", "This report has already been resolved.", 409)

    if payload.action in {"HIDE", "RESTORE"}:
        _posts(request).set_status(
            report.post_id,
            "HIDDEN" if payload.action == "HIDE" else "ACTIVE",
            moderator.user_id,
            payload.reason,
        )

    report.status = "DISMISSED" if payload.action == "DISMISS" else "RESOLVED"
    report.resolution = payload.action
    report.resolved_by = moderator.user_id
    report.resolved_at = utcnow()
    session.add(
        ModerationAction(
            report_id=report.report_id,
            post_id=report.post_id,
            actor_id=moderator.user_id,
            action=payload.action,
            reason=payload.reason,
        )
    )
    enqueue_event(
        session,
        event_type="REPORT_RESOLVED",
        entity_id=report.report_id,
        payload={
            "report_id": report.report_id,
            "post_id": report.post_id,
            "action": payload.action,
            "actor_id": moderator.user_id,
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    reporter = _author_summaries(_users(request), [report.reporter_id]).get(report.reporter_id)
    return _report_out(report, reporter)


@router.post("/moderation/posts/{post_id}/hide", response_model=ActionOut)
def hide_post(
    post_id: int,
    payload: DirectActionRequest,
    request: Request,
    session: DbSession,
    moderator: Moderator,
) -> ActionOut:
    if _posts(request).get_post(post_id) is None:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    _posts(request).set_status(post_id, "HIDDEN", moderator.user_id, payload.reason)
    action = ModerationAction(
        report_id=None,
        post_id=post_id,
        actor_id=moderator.user_id,
        action="HIDE",
        reason=payload.reason,
    )
    session.add(action)
    session.flush()
    enqueue_event(
        session,
        event_type="MODERATION_ACTION",
        entity_id=action.action_id,
        payload={
            "action_id": action.action_id,
            "post_id": post_id,
            "actor_id": moderator.user_id,
            "action": "HIDE",
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    actor = _author_summaries(_users(request), [moderator.user_id]).get(moderator.user_id)
    return _action_out(action, actor)


@router.post("/moderation/posts/{post_id}/restore", response_model=ActionOut)
def restore_post(
    post_id: int,
    payload: DirectActionRequest,
    request: Request,
    session: DbSession,
    moderator: Moderator,
) -> ActionOut:
    if _posts(request).get_post(post_id) is None:
        raise AppError("POST_NOT_FOUND", "Post not found.", 404)
    _posts(request).set_status(post_id, "ACTIVE", moderator.user_id, payload.reason)
    action = ModerationAction(
        report_id=None,
        post_id=post_id,
        actor_id=moderator.user_id,
        action="RESTORE",
        reason=payload.reason,
    )
    session.add(action)
    session.flush()
    enqueue_event(
        session,
        event_type="MODERATION_ACTION",
        entity_id=action.action_id,
        payload={
            "action_id": action.action_id,
            "post_id": post_id,
            "actor_id": moderator.user_id,
            "action": "RESTORE",
        },
        source_service=settings.service_name,
        outbox_model=OutboxEvent,
    )
    session.commit()
    actor = _author_summaries(_users(request), [moderator.user_id]).get(moderator.user_id)
    return _action_out(action, actor)


@router.get("/moderation/actions", response_model=ActionListResponse)
def list_actions(
    request: Request,
    session: DbSession,
    moderator: Moderator,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> ActionListResponse:
    limit = clamp_limit(limit)
    query = select(ModerationAction)
    cursor_data = decode_cursor(cursor, settings.effective_cursor_secret)
    if cursor_data:
        query = query.where(
            tuple_(ModerationAction.created_at, ModerationAction.action_id)
            < tuple_(
                parse_cursor_datetime(cursor_data.get("created_at")),
                parse_cursor_int(cursor_data.get("action_id")),
            )
        )
    rows = session.scalars(
        query.order_by(ModerationAction.created_at.desc(), ModerationAction.action_id.desc()).limit(
            limit + 1
        )
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(
            {
                "created_at": cursor_time(rows[-1].created_at),
                "action_id": rows[-1].action_id,
            },
            settings.effective_cursor_secret,
        )
        if has_more and rows
        else None
    )
    actors = _author_summaries(
        _users(request), list(dict.fromkeys(row.actor_id for row in rows))
    )
    return ActionListResponse(
        items=[_action_out(row, actors.get(row.actor_id)) for row in rows],
        next_cursor=next_cursor,
    )
