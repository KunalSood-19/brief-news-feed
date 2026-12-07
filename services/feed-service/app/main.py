from __future__ import annotations

from contextlib import asynccontextmanager

from brief_common.app import create_app
from brief_common.db import make_engine, make_session_factory
from brief_common.events import start_event_infrastructure

from .clients import InteractionClient, PostServiceClient, SocialGraphClient, UserServiceClient
from .config import settings
from .events import cache as feed_cache
from .events import handlers
from .models import OutboxEvent, ProcessedEvent
from .router import router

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
        handlers=handlers,
    )
    try:
        yield
    finally:
        infrastructure.stop()


app = create_app(
    settings=settings,
    title="Feed Service",
    description=(
        "Fan-out-on-read home feed with signed cursor pagination, a 30 second Redis "
        "first-page cache, mandatory visibility revalidation and local follow projection."
    ),
    routers=[router],
    engine=engine,
    session_factory=session_factory,
    handlers=handlers,
    processed_model=ProcessedEvent,
    outbox_model=OutboxEvent,
    lifespan=lifespan,
)
app.state.cache = feed_cache
app.state.social_graph = SocialGraphClient(settings)
app.state.posts = PostServiceClient(settings)
app.state.users = UserServiceClient(settings)
app.state.interactions = InteractionClient(settings)
