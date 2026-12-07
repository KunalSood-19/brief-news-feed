"""Transactional outbox, event relay and at-least-once consumers.

The outbox row is written in the same database transaction as the domain
change. Publication happens afterwards; delivery is explicitly at-least-once.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx
import pika
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_serializer
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from .config import BaseServiceSettings
from .context import get_correlation_id, get_request_id
from .logging import get_logger
from .metrics import (
    EVENTS_CONSUMED,
    EVENTS_PUBLISHED,
    EVENT_FAILURES,
    OUTBOX_PENDING,
)
from .models import utcnow
from .security import require_internal_token

logger = get_logger("brief.events")

Handler = Callable[[Session, "EventEnvelope"], None]


def _iso_utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: str = Field(min_length=1, max_length=64)
    event_type: str = Field(min_length=1, max_length=64)
    event_version: int = 1
    occurred_at: datetime
    source_service: str
    entity_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str | None = None

    @field_serializer("occurred_at")
    def _serialize_occurred_at(self, value: datetime) -> str:
        return _iso_utc(value)


def enqueue_event(
    session: Session,
    *,
    event_type: str,
    entity_id: str | int,
    payload: dict[str, Any],
    source_service: str,
    correlation_id: str | None = None,
    event_version: int = 1,
    outbox_model,
) -> Any:
    row = outbox_model(
        event_id=str(uuid.uuid4()),
        event_type=event_type,
        event_version=event_version,
        occurred_at=utcnow(),
        source_service=source_service,
        entity_id=str(entity_id),
        payload=payload,
        correlation_id=correlation_id or get_correlation_id(),
    )
    session.add(row)
    return row


def _envelope_from_row(row) -> EventEnvelope:
    return EventEnvelope(
        event_id=row.event_id,
        event_type=row.event_type,
        event_version=row.event_version,
        occurred_at=row.occurred_at,
        source_service=row.source_service,
        entity_id=row.entity_id,
        payload=row.payload or {},
        correlation_id=row.correlation_id,
    )


# --------------------------------------------------------------------------- #
# Transports
# --------------------------------------------------------------------------- #
class RabbitTransport:
    def __init__(self, settings: BaseServiceSettings) -> None:
        if not settings.rabbitmq_url:
            raise ValueError("RABBITMQ_URL is required for the rabbitmq transport")
        self.settings = settings
        self._connection: pika.BlockingConnection | None = None
        self._channel = None
        self._lock = threading.Lock()

    def _connect(self):
        params = pika.URLParameters(self.settings.rabbitmq_url)
        params.heartbeat = 60
        params.blocked_connection_timeout = 30
        connection = pika.BlockingConnection(params)
        channel = connection.channel()
        channel.exchange_declare(
            exchange=self.settings.event_exchange,
            exchange_type="topic",
            durable=True,
        )
        return connection, channel

    def publish(self, envelope: EventEnvelope) -> None:
        body = envelope.model_dump_json().encode("utf-8")
        with self._lock:
            if self._connection is None or self._connection.is_closed:
                self._connection, self._channel = self._connect()
            assert self._channel is not None
            self._channel.basic_publish(
                exchange=self.settings.event_exchange,
                routing_key=envelope.event_type,
                body=body,
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=2,
                    message_id=envelope.event_id,
                    correlation_id=envelope.correlation_id,
                    headers={"event_version": envelope.event_version},
                ),
            )

    def close(self) -> None:
        with self._lock:
            if self._connection and not self._connection.is_closed:
                self._connection.close()
            self._connection = None
            self._channel = None


class HttpTransport:
    """Local-development fan-out used when RabbitMQ is unavailable."""

    def __init__(self, settings: BaseServiceSettings) -> None:
        self.subscribers = settings.event_subscriber_list
        self.token = settings.internal_token
        self._client = httpx.Client(timeout=httpx.Timeout(5.0, connect=2.0))

    def publish(self, envelope: EventEnvelope) -> None:
        if not self.subscribers:
            raise RuntimeError("no HTTP event subscribers configured")
        body = envelope.model_dump(mode="json")
        for url in self.subscribers:
            response = self._client.post(
                url,
                json=body,
                headers={
                    "X-Internal-Token": self.token,
                    "X-Request-ID": get_request_id(),
                    "X-Correlation-ID": get_correlation_id(),
                },
            )
            if response.status_code >= 400:
                raise RuntimeError(f"subscriber {url} returned {response.status_code}")

    def close(self) -> None:
        self._client.close()


def build_transport(settings: BaseServiceSettings):
    if settings.event_transport == "rabbitmq":
        return RabbitTransport(settings)
    if settings.event_transport == "http":
        return HttpTransport(settings)
    return None


# --------------------------------------------------------------------------- #
# Relay
# --------------------------------------------------------------------------- #
class OutboxRelay(threading.Thread):
    def __init__(
        self,
        *,
        settings: BaseServiceSettings,
        session_factory: sessionmaker[Session],
        outbox_model,
        transport,
    ) -> None:
        super().__init__(name=f"outbox-relay-{settings.service_name}", daemon=True)
        self.settings = settings
        self.session_factory = session_factory
        self.outbox_model = outbox_model
        self.transport = transport
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        logger.info("outbox_relay_started", extra={"transport": self.settings.event_transport})
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception:
                logger.error("outbox_relay_tick_failed", exc_info=True)
            self._stop.wait(self.settings.outbox_poll_seconds)
        logger.info("outbox_relay_stopped")

    def _tick(self) -> None:
        now = utcnow()
        with self.session_factory() as session:
            rows = session.scalars(
                select(self.outbox_model)
                .where(
                    self.outbox_model.published_at.is_(None),
                    or_(
                        self.outbox_model.next_attempt_at.is_(None),
                        self.outbox_model.next_attempt_at <= now,
                    ),
                )
                .order_by(self.outbox_model.id)
                .limit(50)
            ).all()
            pending = [
                (row.id, row.event_id, row.event_type, row.attempts, _envelope_from_row(row))
                for row in rows
            ]

        if not pending:
            return

        successes: list[int] = []
        failures: list[tuple[int, str, int]] = []
        for row_id, event_id, event_type, attempts, envelope in pending:
            if self._stop.is_set():
                break
            try:
                self.transport.publish(envelope)
            except Exception as exc:  # noqa: BLE001 - transport failures are retried
                failures.append((row_id, str(exc)[:500], attempts))
                EVENT_FAILURES.labels(service=self.settings.service_name, event_type=event_type).inc()
                logger.warning(
                    "event_publish_failed",
                    extra={"event_type": event_type, "event_id": event_id},
                )
            else:
                successes.append(row_id)
                EVENTS_PUBLISHED.labels(service=self.settings.service_name, event_type=event_type).inc()

        if successes or failures:
            with self.session_factory() as session:
                if successes:
                    for row in session.scalars(
                        select(self.outbox_model).where(self.outbox_model.id.in_(successes))
                    ).all():
                        row.published_at = utcnow()
                        row.attempts = row.attempts + 1
                        row.last_error = None
                for row_id, error, attempts in failures:
                    row = session.get(self.outbox_model, row_id)
                    if row:
                        row.attempts = attempts + 1
                        row.last_error = error
                        delay = min(300, 2 ** min(attempts + 1, 8))
                        row.next_attempt_at = utcnow() + timedelta(seconds=delay)
                session.commit()


# --------------------------------------------------------------------------- #
# Consumer
# --------------------------------------------------------------------------- #
def handle_event(
    *,
    session_factory: sessionmaker[Session],
    envelope: EventEnvelope,
    handlers: dict[str, Handler],
    processed_model,
    consumer_name: str,
) -> str:
    session = session_factory()
    try:
        existing = session.get(processed_model, (envelope.event_id, consumer_name))
        if existing is not None:
            return "duplicate"
        handler = handlers.get(envelope.event_type)
        if handler is not None:
            handler(session, envelope)
        session.add(
            processed_model(
                event_id=envelope.event_id,
                consumer=consumer_name,
                processed_at=utcnow(),
            )
        )
        session.commit()
        return "processed" if handler is not None else "ignored"
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


class RabbitEventConsumer(threading.Thread):
    def __init__(
        self,
        *,
        settings: BaseServiceSettings,
        session_factory: sessionmaker[Session],
        processed_model,
        handlers: dict[str, Handler],
        consumer_name: str,
    ) -> None:
        super().__init__(name=f"event-consumer-{consumer_name}", daemon=True)
        self.settings = settings
        self.session_factory = session_factory
        self.processed_model = processed_model
        self.handlers = handlers
        self.consumer_name = consumer_name
        self.queue = f"brief.{consumer_name}.events"
        self.dlq = f"brief.{consumer_name}.dlq"
        self.dlx = f"{settings.event_exchange}.dlx"
        self._stop = threading.Event()
        self._connection: pika.BlockingConnection | None = None

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        logger.info("event_consumer_started", extra={"consumer": self.consumer_name, "queue": self.queue})
        while not self._stop.is_set():
            try:
                self._consume()
            except Exception:
                logger.error("event_consumer_connection_failed", exc_info=True)
                self._stop.wait(5)
        logger.info("event_consumer_stopped", extra={"consumer": self.consumer_name})

    def _consume(self) -> None:
        params = pika.URLParameters(self.settings.rabbitmq_url or "")
        params.heartbeat = 60
        params.blocked_connection_timeout = 30
        self._connection = pika.BlockingConnection(params)
        channel = self._connection.channel()
        channel.exchange_declare(self.settings.event_exchange, exchange_type="topic", durable=True)
        channel.exchange_declare(self.dlx, exchange_type="direct", durable=True)
        channel.queue_declare(self.dlq, durable=True)
        channel.queue_bind(self.dlq, self.dlx, routing_key=self.dlq)
        channel.queue_declare(
            self.queue,
            durable=True,
            arguments={
                "x-dead-letter-exchange": self.dlx,
                "x-dead-letter-routing-key": self.dlq,
            },
        )
        for event_type in self.handlers:
            channel.queue_bind(self.queue, self.settings.event_exchange, routing_key=event_type)
        channel.basic_qos(prefetch_count=10)
        channel.basic_consume(queue=self.queue, on_message_callback=self._on_message)
        while not self._stop.is_set() and self._connection.is_open:
            self._connection.process_data_events(time_limit=1)
        try:
            self._connection.close()
        except Exception:
            pass
        self._connection = None

    def _on_message(self, channel, method, properties, body: bytes) -> None:
        event_type = "UNKNOWN"
        try:
            envelope = EventEnvelope.model_validate(json.loads(body))
            event_type = envelope.event_type
            result = handle_event(
                session_factory=self.session_factory,
                envelope=envelope,
                handlers=self.handlers,
                processed_model=self.processed_model,
                consumer_name=self.consumer_name,
            )
            EVENTS_CONSUMED.labels(
                service=self.settings.service_name, event_type=event_type, result=result
            ).inc()
            channel.basic_ack(method.delivery_tag)
        except Exception:
            EVENT_FAILURES.labels(service=self.settings.service_name, event_type=event_type).inc()
            logger.error("event_handler_failed", extra={"event_type": event_type}, exc_info=True)
            retries = int((properties.headers or {}).get("x-brief-retry", 0)) if properties else 0
            try:
                if retries < 3:
                    time.sleep(min(2 ** retries, 5))
                    channel.basic_publish(
                        exchange=self.settings.event_exchange,
                        routing_key=event_type,
                        body=body,
                        properties=pika.BasicProperties(
                            content_type="application/json",
                            delivery_mode=2,
                            message_id=properties.message_id if properties else None,
                            correlation_id=properties.correlation_id if properties else None,
                            headers={"x-brief-retry": retries + 1},
                        ),
                    )
                else:
                    channel.basic_publish(
                        exchange=self.dlx,
                        routing_key=self.dlq,
                        body=body,
                        properties=pika.BasicProperties(
                            content_type="application/json",
                            delivery_mode=2,
                            headers={"x-brief-retry": retries},
                        ),
                    )
                    logger.error("event_sent_to_dlq", extra={"event_type": event_type})
                channel.basic_ack(method.delivery_tag)
            except Exception:
                channel.basic_nack(method.delivery_tag, requeue=True)


def build_internal_events_router(
    *,
    settings: BaseServiceSettings,
    session_factory: sessionmaker[Session],
    processed_model,
    handlers: dict[str, Handler],
    consumer_name: str,
) -> APIRouter:
    router = APIRouter(prefix="/internal", tags=["internal"])

    @router.post("/events")
    def receive_event(
        envelope: EventEnvelope,
        _: None = Depends(require_internal_token(settings)),
    ) -> dict[str, str]:
        result = handle_event(
            session_factory=session_factory,
            envelope=envelope,
            handlers=handlers,
            processed_model=processed_model,
            consumer_name=consumer_name,
        )
        EVENTS_CONSUMED.labels(
            service=settings.service_name, event_type=envelope.event_type, result=result
        ).inc()
        return {"status": result}

    return router


class EventInfrastructure:
    def __init__(self) -> None:
        self.relay: OutboxRelay | None = None
        self.consumer: RabbitEventConsumer | None = None
        self.transport = None

    def stop(self) -> None:
        if self.relay:
            self.relay.stop()
            self.relay.join(timeout=5)
        if self.consumer:
            self.consumer.stop()
            self.consumer.join(timeout=5)
        if self.transport and hasattr(self.transport, "close"):
            try:
                self.transport.close()
            except Exception:
                pass


def start_event_infrastructure(
    *,
    settings: BaseServiceSettings,
    session_factory: sessionmaker[Session],
    outbox_model,
    processed_model,
    handlers: dict[str, Handler],
) -> EventInfrastructure:
    infra = EventInfrastructure()
    transport = build_transport(settings)
    if transport is None:
        logger.warning(
            "event_transport_disabled",
            extra={"service": settings.service_name},
        )
        return infra

    if settings.event_transport == "http" and not settings.event_subscriber_list:
        logger.warning("event_transport_has_no_subscribers", extra={"service": settings.service_name})
        return infra
    if settings.event_transport == "rabbitmq" and not settings.rabbitmq_url:
        logger.warning("event_transport_missing_rabbitmq_url", extra={"service": settings.service_name})
        return infra

    infra.transport = transport
    infra.relay = OutboxRelay(
        settings=settings,
        session_factory=session_factory,
        outbox_model=outbox_model,
        transport=transport,
    )
    infra.relay.start()

    if settings.event_transport == "rabbitmq" and handlers:
        infra.consumer = RabbitEventConsumer(
            settings=settings,
            session_factory=session_factory,
            processed_model=processed_model,
            handlers=handlers,
            consumer_name=settings.service_name,
        )
        infra.consumer.start()

    return infra


def pending_event_count(session_factory: sessionmaker[Session], outbox_model) -> int:
    with session_factory() as session:
        return int(
            session.scalar(
                select(func.count()).select_from(outbox_model).where(outbox_model.published_at.is_(None))
            )
            or 0
        )
