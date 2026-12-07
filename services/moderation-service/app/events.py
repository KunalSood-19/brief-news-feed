from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.orm import Session

from brief_common.events import EventEnvelope
from brief_common.models import utcnow

from .models import Report


def handle_post_deleted(session: Session, envelope: EventEnvelope) -> None:
    post_id = int(envelope.payload.get("post_id") or envelope.entity_id)
    session.execute(
        update(Report)
        .where(Report.post_id == post_id, Report.status == "PENDING")
        .values(
            status="DISMISSED",
            resolution="POST_DELETED",
            resolved_at=utcnow(),
        )
    )


handlers = {
    "POST_DELETED": handle_post_deleted,
}
