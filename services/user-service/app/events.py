from __future__ import annotations

from sqlalchemy.orm import Session

from brief_common.events import EventEnvelope

from .models import Profile


def handle_user_created(session: Session, envelope: EventEnvelope) -> None:
    """Idempotently project a newly registered auth account into a profile."""
    payload = envelope.payload
    user_id = int(payload.get("user_id") or envelope.entity_id)
    username = str(payload.get("username") or "").strip().lower()
    display_name = " ".join(str(payload.get("display_name") or "").split())
    if not username or not display_name:
        raise ValueError("USER_CREATED payload is missing username or display_name")

    profile = session.get(Profile, user_id)
    if profile is None:
        session.add(
            Profile(
                user_id=user_id,
                username=username,
                display_name=display_name,
                bio="",
            )
        )
    else:
        profile.username = username
        profile.display_name = display_name
