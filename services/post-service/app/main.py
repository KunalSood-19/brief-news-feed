from __future__ import annotations

from contextlib import asynccontextmanager

from brief_common.app import create_app
from brief_common.db import make_engine, make_session_factory
from brief_common.events import start_event_infrastructure

from .clients import MediaClient, SocialGraphClient
from .config import settings
from .models import OutboxEvent, ProcessedEvent
from .router import internal_router, router, users_router

engine = make_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    echo=settings.db_echo,
)
session_factory = make_session_factory(engine)


@asynccontextmanager
async def lifespan(app):
    infrastructure = start_event_infrastructure(
        settings=settings,
        session_factory=session_factory,
        outbox_model=OutboxEvent,
        processed_model=ProcessedEvent,
        handlers={},
    )
    try:
        yield
    finally:
        infrastructure.stop()


app = create_app(
    settings=settings,
    title="Post Service",
    description=(
        "Post creation, editing, deletion, visibility checks, moderation status transitions "
        "and profile timelines for Brief. Owns its own post database."
    ),
    routers=[router, users_router, internal_router],
    engine=engine,
    session_factory=session_factory,
    outbox_model=OutboxEvent,
    lifespan=lifespan,
)
app.state.social_graph = SocialGraphClient(settings)
app.state.media = MediaClient(settings)
