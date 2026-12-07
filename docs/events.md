# Events and the outbox

Brief uses at-least-once delivery with idempotent consumers. This note describes the
envelope, the outbox row, transport behaviour and how to operate the queue.

## Envelope

```json
{
  "event_id": "8f14e45f-ceea-467f-a1d0-5d3f9d0b2a11",
  "event_type": "POST_CREATED",
  "event_version": 1,
  "occurred_at": "2026-12-07T09:00:00.000000Z",
  "source_service": "post-service",
  "entity_id": "42",
  "payload": { "post_id": 42, "author_id": 7, "has_media": false, "created_at": "…" },
  "correlation_id": "d1f0…"
}
```

`event_id` is the idempotency key. `entity_id` is a string even for numeric IDs so the
envelope stays generic. `correlation_id` propagates the originating request ID for
tracing. `event_version` allows additive payload changes; consumers must ignore unknown
fields.

## Outbox row

Every service declares its own `OUTBOX_EVENTS` table using `OutboxEventMixin`:

| Column | Meaning |
| --- | --- |
| `id` | local auto-increment sequence |
| `event_id` | globally unique UUID |
| `event_type` | routing key, e.g. `POST_HIDDEN` |
| `event_version` | schema version |
| `occurred_at` | domain timestamp |
| `source_service` | producer name |
| `entity_id` | affected aggregate |
| `payload` | JSON body |
| `correlation_id` | request trace |
| `published_at` | null until the broker confirms |
| `next_attempt_at` | backoff schedule for failed publishes |
| `attempts` | publish attempt count |
| `last_error` | truncated error text |

The business row and the outbox row are written in **one transaction**. If the commit
fails, neither exists; if it succeeds, the event will eventually be published. There is
no dual-write window.

## Relay

`OutboxRelay` is a daemon thread started at service startup (unless
`EVENT_TRANSPORT=disabled`):

1. Every `OUTBOX_POLL_SECONDS` (default 1s), select up to 50 unpublished rows whose
   `next_attempt_at` is due, ordered by `id`.
2. Publish each through the configured transport.
3. On success, set `published_at`, increment `attempts`, clear `last_error`.
4. On failure, increment `attempts`, store the error, and schedule
   `next_attempt_at = now + min(300, 2^attempts)` seconds. Publishing never blocks the
   API process beyond that tick.

Rows are retained for audit. A cleanup job can delete rows older than N days once
operations are comfortable doing so.

## RabbitMQ topology

- One durable topic exchange: `brief.events` (configurable).
- Producers publish with `delivery_mode=2`, `message_id=event_id`,
  `correlation_id`, and the event type as routing key.
- Each consumer owns a durable queue named `brief.{consumer}.events`, bound to the
  event types it handles. Queues survive broker restarts.
- Each queue declares `x-dead-letter-exchange = brief.events.dlx` and
  `x-dead-letter-routing-key = brief.{consumer}.dlq`; the DLQ is a durable queue bound
  to the direct DLX.
- Consumers use manual acknowledgements. A handler error is retried up to **3 times**
  with `min(2^retry, 5)` seconds of sleep, then the message is published to the DLX and
  the original delivery is acked. If even the DLX publish fails, the original is nacked
  with requeue.

This is at-least-once: a crash between handling and ack redelivers the message.

## Consumer idempotency

`handle_event` runs the handler and inserts `(event_id, consumer)` into
`PROCESSED_EVENTS` in the same transaction. A duplicate delivery finds the row and
returns `"duplicate"` without re-running the handler. The ledger is what turns
at-least-once delivery into effectively-once effects.

Handler payloads are validated defensively; malformed payloads raise and follow the
retry/DLQ path rather than silently succeeding.

## HTTP transport (local development)

When `EVENT_TRANSPORT=http`, the relay posts the same envelope to each URL in
`EVENT_SUBSCRIBERS` (`.../internal/events`) with `X-Internal-Token`,
`X-Request-ID` and `X-Correlation-ID`. Each service exposes that endpoint through
`build_internal_events_router`, which calls the same `handle_event` path and returns
`{"status": "processed"|"duplicate"|"ignored"}`.

Non-2xx responses are treated as publish failures and retried by the outbox, preserving
the same semantics. This transport is for a single-machine dev stack; it has no broker
durability or DLQ.

## Event catalogue

| Event | Payload highlights | Consumers |
| --- | --- | --- |
| `USER_CREATED` | `user_id`, `username`, `display_name` | user |
| `USER_FOLLOWED` | `follower_id`, `followed_id` | feed |
| `USER_UNFOLLOWED` | `follower_id`, `followed_id` | feed |
| `USER_BLOCKED` | `blocker_id`, `blocked_id` | feed |
| `USER_UNBLOCKED` | `blocker_id`, `blocked_id` | feed |
| `POST_CREATED` | `post_id`, `author_id`, `has_media`, `created_at` | feed |
| `POST_DELETED` | `post_id`, `author_id` | feed, interaction, moderation |
| `POST_HIDDEN` | `post_id`, `author_id` | feed |
| `POST_RESTORED` | `post_id`, `author_id` | feed |

## Operating the queues

- Watch `brief_outbox_pending_events` (alert > 100 for 10m) and
  `brief_event_failures_total` (alert > 5 in 10m).
- Inspect `brief.{consumer}.dlq` in the RabbitMQ management UI. Requeue a message by
  publishing it back to `brief.events` with the same `event_id`; the ledger makes a
  re-run safe.
- If a consumer is rebuilt from scratch, its ledger disappears with its database, so
  redelivery may re-apply handlers. All handlers are written to be idempotent
  (upserts, deletes, or "set absolute state") for exactly this reason.
