from __future__ import annotations

from contextlib import asynccontextmanager

from brief_common.app import create_app
from brief_common.db import make_engine, make_session_factory
from brief_common.events import start_event_infrastructure

from .clients import UserServiceClient
from .config import settings
from .models import OutboxEvent, ProcessedEvent
from .router import internal_router, router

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
    title="Social Graph Service",
    description=(
        "Follow and block relationships, bidirectional block enforcement and relationship "
        "queries for Brief. Owns its own social graph database."
    ),
    routers=[router, internal_router],
    engine=engine,
    session_factory=session_factory,
    outbox_model=OutboxEvent,
    lifespan=lifespan,
)
app.state.users = UserServiceClient(settings)
