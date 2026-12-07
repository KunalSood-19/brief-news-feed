# Architecture

Brief is eight services, not a modular monolith. This note records the rules that keep
the boundaries real and the places where those rules intentionally bend.

## Service boundaries

| Service | Data it owns | Data it may read over HTTP | Never does |
| --- | --- | --- | --- |
| auth | credentials, refresh sessions, roles | user (profile saga) | read profiles from its own DB |
| user | profiles, avatar media id | social (relationship status), media (metadata) | store credentials or follows |
| social-graph | follows, blocks | nothing required | store profiles or posts |
| post | posts, idempotency keys, moderation status | social (blocks), media (metadata) | store likes, comments, feed caches |
| feed | follow projection, cached cursor metadata | social, post, user, interaction | write to any other service's DB |
| interaction | likes, comments | post (visibility), user (authors) | mutate post counts directly |
| media | object metadata, ownership, attachment | post (visibility/status) | serve media without an access check |
| moderation | reports, actions, snapshots | post (detail/status), user (reporter) | delete posts or edit their content |

The shared Python package is only infrastructure: settings, logging, context, errors,
JWT/internal auth, database session helpers, cursor encoding, outbox/events, HTTP client,
metrics, health and the app factory. If a helper needs to know what a "post" is, it
belongs in a service, not in `brief_common`.

## Synchronous vs asynchronous

- **Synchronous HTTP** is used when the caller needs the answer to render a response now:
  feed hydration, visibility checks, profile lookups, media metadata.
- **Asynchronous events** are used for state propagation: profile creation, follows,
  blocks, post lifecycle, cache invalidation, report cleanup.
- A synchronous call must be **safe to fail**: the feed degrades authors/interactions
  fields but fails closed on visibility; the interaction and moderation services return
  `503` when they cannot confirm post visibility; the media service refuses to serve
  rather than guessing.

No service uses a distributed transaction. The only transactional boundary is one
service's database, which is why every event is written to an outbox in the same
transaction as the state change.

## Failure philosophy

| Dependency failure | Behaviour |
| --- | --- |
| Redis down | feed falls back to SQL candidates; cache errors are logged, not raised |
| RabbitMQ down | outbox rows accumulate; relay retries with exponential backoff; API stays up |
| user-service down | feed omits author data with a placeholder; profile pages return 503 |
| interaction-service down | feed returns posts with zeroed summaries |
| post-service visibility down | feed, media and interaction fail closed with 503 |
| social-graph down | feed uses its last projection; follow actions fail clearly |
| MinIO down | uploads fail with 503; existing metadata remains but delivery fails |

The rule is: **never invent a positive authorization decision.** Missing data may
degrade the UI; it may not broaden access.

## Why a local follow projection

The feed needs the viewer's following set on every request. Querying social-graph
synchronously on each feed read would make feed latency and availability depend on
social-graph. Instead, feed-service owns `FOLLOWING_PROJECTION`, updated by
`USER_FOLLOWED`/`USER_UNFOLLOWED`/block events.

The projection is a cache with a 60-second freshness window: if it is missing or stale,
the feed refreshes it from social-graph and continues. This means a lost event delays a
follow from appearing in the feed by at most the TTL, but never corrupts the graph
itself (social-graph remains the source of truth).

## Scaling notes

- Services are stateless except for their database; run multiple replicas behind the
  gateway.
- The outbox relay uses a plain `LIMIT 50` poll. For multiple relay replicas, switch the
  selection to `SELECT ... FOR UPDATE SKIP LOCKED`; the schema already supports it.
- Feed SQL candidates are indexed by `(status, created_at, post_id)`. Add a covering
  index on `(author_id, status, created_at, post_id)` if author timeline volume grows.
- The first-page cache key includes viewer and page size. Invalidation is targeted at
  followers of the changed author, capped by `MAX_CACHED_FOLLOWERS`.
