from __future__ import annotations

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from brief_common.events import EventEnvelope

from .models import Comment, Like


def handle_post_deleted(session: Session, envelope: EventEnvelope) -> None:
    post_id = int(envelope.payload.get("post_id") or envelope.entity_id)
    session.execute(delete(Like).where(Like.post_id == post_id))
    session.execute(
        update(Comment)
        .where(Comment.post_id == post_id, Comment.status == "ACTIVE")
        .values(status="DELETED")
    )


handlers = {
    "POST_DELETED": handle_post_deleted,
}
