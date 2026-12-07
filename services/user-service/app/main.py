from __future__ import annotations

from contextlib import asynccontextmanager

from brief_common.app import create_app
from brief_common.db import make_engine, make_session_factory
from brief_common.events import start_event_infrastructure

from .clients import MediaClient, SocialGraphClient
from .config import settings
from .events import handle_user_created
from .models import OutboxEvent, ProcessedEvent
from .router import internal_router, public_router

engine = make_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    echo=settings.db_echo,
)
session_factory = make_session_factory(engine)

handlers = {"USER_CREATED": handle_user_created}


@asynccontextmanager
async def lifespan(app):
    infrastructure = start_event_infrastructure(
        settings=settings,
        session_factory=session_factory,
        outbox_model=OutboxEvent,
        processed_model=ProcessedEvent,
        handlers=handlers,
    )
    try:
        yield
    finally:
        infrastructure.stop()


app = create_app(
    settings=settings,
    title="User Service",
    description="Public profiles, profile editing, user search and profile discovery for Brief.",
    routers=[public_router, internal_router],
    engine=engine,
    session_factory=session_factory,
    handlers=handlers,
    processed_model=ProcessedEvent,
    outbox_model=OutboxEvent,
    lifespan=lifespan,
)
app.state.social_graph = SocialGraphClient(settings)
app.state.media = MediaClient(settings)
