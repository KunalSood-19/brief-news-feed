# Brief

Brief is a production-minded microservices social news feed: a chronological home feed,
follows and blocks, posts with images, likes and comments, and a human moderation queue.
It is built as **eight independently deployable FastAPI services** behind an NGINX
gateway, with a Vue 3 single-page application.

The repository is deliberately not a monolith with folders: every service owns its
database, its migrations, its configuration, its Docker image, its health endpoint and
its tests. Services communicate through HTTP for synchronous reads and a transactional
outbox to RabbitMQ (or a local HTTP fan-out) for asynchronous state changes.

- **Frontend:** Vue 3, Vite, TypeScript, Tailwind CSS, Pinia, Vue Router, Axios, Lucide
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.x, Pydantic 2, Alembic, Pytest
- **Infrastructure:** MySQL 8 (database per service), Redis 7, RabbitMQ 3.13, MinIO,
  NGINX, Prometheus, Grafana, Docker Compose

---

## Contents

1. [Architecture](#architecture)
2. [Services and data ownership](#services-and-data-ownership)
3. [Quick start](#quick-start)
4. [Configuration](#configuration)
5. [API overview](#api-overview)
6. [The feed](#the-feed)
7. [Events and reliability](#events-and-reliability)
8. [Security model](#security-model)
9. [Moderation](#moderation)
10. [Testing](#testing)
11. [Monitoring](#monitoring)
12. [Repository layout](#repository-layout)
13. [Known limitations](#known-limitations)

For a deployment checklist and an honest readiness verdict, see
[`docs/deployment.md`](docs/deployment.md).

---

## Architecture

```mermaid
graph TB
    Browser["Browser<br/>Vue 3 SPA"] -->|"/api/v1/*"| Gateway["NGINX gateway<br/>rate limits · request IDs · JSON errors"]
    Gateway --> Auth["auth-service :8001"]
    Gateway --> User["user-service :8002"]
    Gateway --> Social["social-graph-service :8003"]
    Gateway --> Post["post-service :8004"]
    Gateway --> Feed["feed-service :8005"]
    Gateway --> Interaction["interaction-service :8006"]
    Gateway --> Media["media-service :8007"]
    Gateway --> Moderation["moderation-service :8008"]

    Auth --- AuthDB[("brief_auth_db")]
    User --- UserDB[("brief_user_db")]
    Social --- SocialDB[("brief_social_graph_db")]
    Post --- PostDB[("brief_post_db")]
    Feed --- FeedDB[("brief_feed_db")]
    Interaction --- InteractionDB[("brief_interaction_db")]
    Media --- MediaDB[("brief_media_db")]
    Moderation --- ModerationDB[("brief_moderation_db")]

    Feed -.->|"read cache"| Redis[("Redis")]
    Media -.->|"WebP objects"| MinIO[("MinIO / S3")]
    Auth & User & Social & Post & Feed & Interaction & Media & Moderation -->|"outbox"| Rabbit[["RabbitMQ<br/>durable topic exchange"]]
```

Synchronous calls are only used to *read* another service's data for a response
(for example, the feed hydrating authors). State changes are propagated as events.
No service ever connects to another service's database.

### Request path

1. The SPA calls relative `/api/v1/...` URLs.
2. NGINX assigns `X-Request-ID`, applies per-route rate limits, rejects the `/internal/*`
   namespace from the public internet, and proxies to the owning service.
3. FastAPI validates the JWT (issuer, audience, expiry), applies ownership and visibility
   checks, and returns a consistent envelope.
4. Errors are always `{"error":{"code","message","details"},"request_id":"..."}`.

### Deployment topology

```mermaid
graph LR
    U0["user<br/>HTTPS"] --> C["Caddy<br/>(prod overlay: TLS/HSTS)"]
    C --> G["gateway<br/>(nginx + built SPA)"]
    subgraph Services
        A[auth]
        U[user]
        S[social-graph]
        P[post]
        F[feed]
        I[interaction]
        M[media]
        R[moderation]
    end
    subgraph Data
        My[(MySQL 8)]
        Re[(Redis 7)]
        Ra[(RabbitMQ)]
        Mi[(MinIO)]
    end
    subgraph Observability
        Pr[Prometheus]
        Gr[Grafana]
        Am[Alertmanager]
    end
    G --> A & U & S & P & F & I & M & R
    A & U & S & P & F & I & M & R --> My
    F --> Re
    A & U & S & P & F & I & M & R --> Ra
    M --> Mi
    M -.->|"optional profile"| Cv[ClamAV]
    Pr -->|"/metrics"| A & U & S & P & F & I & M & R
    Pr --> Am
    Gr --> Pr
```

---

## Services and data ownership

Every service is a self-contained FastAPI application with its own settings, SQLAlchemy
models, Alembic migrations, Dockerfile, entrypoint, health endpoints and tests.

| Service | Port | Owns | Responsibility |
| --- | --- | --- | --- |
| `auth-service` | 8001 | `brief_auth_db` | Registration, login, Argon2id hashes, JWT issuance, refresh-session rotation, roles, account status |
| `user-service` | 8002 | `brief_user_db` | Public profiles, display name/bio/avatar, search, suggestions, follows counts projection |
| `social-graph-service` | 8003 | `brief_social_graph_db` | Follows, blocks, relationship status, follower/following lists, block checks |
| `post-service` | 8004 | `brief_post_db` | Post CRUD, idempotent publishing, feed candidates, visibility decisions, moderation status |
| `feed-service` | 8005 | `brief_feed_db` | Home feed assembly, cursor pagination, first-page cache, follow projection |
| `interaction-service` | 8006 | `brief_interaction_db` | Likes and comments, interaction summaries, per-post counts |
| `media-service` | 8007 | `brief_media_db` | Image upload validation and WebP transcoding, object storage, access-checked delivery |
| `moderation-service` | 8008 | `brief_moderation_db` | Reports, moderator queue, hide/restore actions, immutable audit log |

The shared package `shared/python/brief_common` contains **cross-cutting infrastructure
only**: configuration, structured logging, request context, error envelopes, JWT and
internal-token helpers, database sessions, cursor encoding, the transactional outbox,
event transports, the HTTP client, Prometheus metrics, health endpoints and the app
factory. It contains no business entities and no shared tables.

```mermaid
erDiagram
    AUTH_USERS ||--o{ REFRESH_TOKENS : has
    AUTH_USERS ||--o{ OUTBOX_EVENTS : emits
    PROFILES ||--o{ OUTBOX_EVENTS : emits
    FOLLOWS ||--o{ OUTBOX_EVENTS : emits
    POSTS ||--o{ OUTBOX_EVENTS : emits
    POSTS ||--o{ LIKES : receives
    POSTS ||--o{ COMMENTS : receives
    REPORTS ||--o{ MODERATION_ACTIONS : produces
    FOLLOWING_PROJECTION }o--|| AUTH_USERS : "viewer follows"
```

---

## Quick start

### Option A — Docker Compose (primary target)

Requires Docker Desktop / Docker Engine with Compose v2.24+.

```powershell
# Generate a .env with fresh application/infrastructure secrets and matching
# MySQL passwords. This also writes a git-ignored init script so the database
# users match the URLs in .env on first boot.
powershell -ExecutionPolicy Bypass -File scripts\generate-env.ps1

docker compose up --build
```

On macOS/Linux use `./scripts/generate-env.sh` (add `--production --domain
brief.example.com` for the TLS overlay).

If you prefer to edit values yourself, `Copy-Item .env.example .env` also works,
but the example secrets are development-only and must be replaced.

Then open:

| URL | What |
| --- | --- |
| <http://localhost:8080> | Brief SPA through the gateway |
| <http://localhost:15672> | RabbitMQ management (`RABBITMQ_DEFAULT_USER/PASS`) |
| <http://localhost:9001> | MinIO console (`MINIO_ROOT_USER/PASSWORD`) |
| <http://localhost:9090> | Prometheus |
| <http://localhost:9093> | Alertmanager |
| <http://localhost:3000> | Grafana (`GRAFANA_ADMIN_USER/PASSWORD`) |

MySQL initializes the eight databases and least-privilege users automatically from
`infra/mysql/init/01-databases.sql` (plus the generated `02-generated.sql`) on first
boot. Each service runs `alembic upgrade head` in its entrypoint and waits for MySQL
first.

#### Production edge (TLS, no public infrastructure ports)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\generate-env.ps1 `
  -Production -Domain brief.example.com -Force

# Fill SMTP_HOST / SMTP_USERNAME / SMTP_PASSWORD in .env first.
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Caddy obtains and renews TLS certificates for `BRIEF_DOMAIN`, proxies to the internal
gateway, and redirects HTTP to HTTPS. The overlay binds MySQL, RabbitMQ, MinIO,
Prometheus, Alertmanager and Grafana to `127.0.0.1` only; ports 80/443 are the only
public entry points. See [`docs/deployment.md`](docs/deployment.md).

> **Status:** Docker was not available in the development environment used to build
> this repository, so the Compose stack itself has **not** been executed here. Every
> service, migration and the full HTTP journey have been verified against a real
> MySQL 8 server locally (see [Testing](#testing)). Treat Compose as the intended
> deployment and review it before production use.

### Option B — local Windows development (verified)

This path needs Python 3.10+, Node 20+, and (optionally) MySQL 8. It uses one SQLite
database per service, disables Redis and RabbitMQ, uses an HTTP event fan-out and stores
media on the local filesystem.

```powershell
cd brief

# 1. Python environment
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e shared/python
Get-ChildItem services\*\requirements.txt | ForEach-Object {
    .\.venv\Scripts\python.exe -m pip install -r $_.FullName
}

# 2. Start all eight services (runs migrations, writes .local\logs)
powershell -ExecutionPolicy Bypass -File scripts\run-local.ps1

# 3. Frontend
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api/v1` to the eight ports.

Optional demo content (four accounts, posts, follows, likes, comments):

```powershell
.\.venv\Scripts\python.exe scripts\seed_demo.py
```

Demo password: `brief-demo-password-1`; the `moderator` account can open `/moderation`.

Stop services with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1
```

### Option C — local MySQL instead of SQLite

```powershell
# Create databases/users on an existing MySQL server (default port 3307 here)
powershell -ExecutionPolicy Bypass -File scripts\bootstrap-mysql.ps1 -Port 3307

# Point each service at its database, e.g.
$env:DATABASE_URL = "mysql+pymysql://brief_auth:brief_auth_dev_pw@127.0.0.1:3307/brief_auth_db?charset=utf8mb4"
```

All eight Alembic migrations were executed successfully against MySQL 8.0.42.

---

## Configuration

All configuration is environment-driven (`pydantic-settings`). Copy `.env.example` to
`.env` for Compose. Never commit `.env`.

| Variable | Purpose |
| --- | --- |
| `JWT_SECRET` | HS256 signing key, at least 48 characters in production, identical across services |
| `JWT_ISSUER` / `JWT_AUDIENCE` | Validated on every request (`brief-auth` / `brief-api`) |
| `INTERNAL_TOKEN` | Shared secret for `/internal/*` service-to-service calls |
| `CURSOR_SECRET` | HMAC key that makes pagination cursors tamper-evident |
| `ACCESS_TOKEN_TTL_SECONDS` | Access-token lifetime, default 900 |
| `REFRESH_TOKEN_TTL_DAYS` | Refresh-session lifetime, default 30 |
| `DATABASE_URL` | Per-service SQLAlchemy URL (MySQL in Compose, SQLite locally) |
| `REDIS_URL` | Feed first-page cache; empty disables caching |
| `RABBITMQ_URL` | AMQP transport; empty with `EVENT_TRANSPORT=http` uses HTTP fan-out |
| `EVENT_TRANSPORT` | `rabbitmq`, `http` (local), or `disabled` (tests) |
| `EVENT_SUBSCRIBERS` | Comma-separated `/internal/events` URLs for HTTP transport |
| `MEDIA_STORAGE` | `s3` (MinIO) or `local` |
| `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Object storage |
| `MAX_UPLOAD_BYTES` | Upload limit, default 8 MiB |
| `CLAMAV_HOST`, `CLAMAV_PORT`, `CLAMAV_FAIL_CLOSED` | Optional malware scanning; empty disables it |
| `REQUIRE_EMAIL_VERIFICATION` | Block login until the email link is opened |
| `EMAIL_TRANSPORT`, `SMTP_*` | `log` for development or SMTP delivery for verification/reset |
| `CORS_ORIGINS` | Comma-separated allowed origins |
| `PUBLIC_BASE_URL` | Absolute URL used in share/meta links and email links |

Production hardening is partly automated: `scripts/generate-env.ps1` creates fresh
secrets and matching MySQL users, and the shared config validator refuses to start in
production with placeholder secrets, SQLite, plain-HTTP origins, an in-process event
transport, missing Redis or undeliverable email settings. Use a secret manager for real
deployments, terminate TLS at the edge (the Caddy overlay does this), and replace HS256
with RS256 if tokens must be verified by third parties.

---

## API overview

All public endpoints are under `/api/v1` and require
`Authorization: Bearer <access_token>` except the account lifecycle endpoints. Lists use
cursor pagination and return `{items, next_cursor}`. Errors use the shared envelope.

| Method | Path | Service | Notes |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register` | auth | Creates credentials + profile saga; returns tokens or `verification_required` |
| `POST` | `/api/v1/auth/login` | auth | Sets `brief_refresh` httpOnly cookie; `429` when locked |
| `POST` | `/api/v1/auth/verify-email` | auth | Consumes a verification token, signs the user in |
| `POST` | `/api/v1/auth/resend-verification` | auth | Issues a fresh verification link |
| `POST` | `/api/v1/auth/forgot-password` | auth | Sends a single-use reset link; never reveals account existence |
| `POST` | `/api/v1/auth/reset-password` | auth | Sets a new password and revokes all sessions |
| `POST` | `/api/v1/auth/refresh` | auth | Requires `X-Requested-With: brief`; rotates refresh token |
| `POST` | `/api/v1/auth/logout` | auth | Revokes the current refresh session |
| `GET` | `/api/v1/auth/sessions` | auth | Lists live sessions, marks the current one |
| `GET` | `/api/v1/users/{id}` | user | Public profile |
| `PATCH` | `/api/v1/users/me` | user | Display name, bio, avatar |
| `GET` | `/api/v1/users/search?q=` | user | Username/display-name search |
| `PUT/DELETE` | `/api/v1/follows/{id}` | social | Idempotent follow/unfollow |
| `PUT/DELETE` | `/api/v1/blocks/{id}` | social | Idempotent block/unblock |
| `GET` | `/api/v1/users/{id}/posts` | post | Author timeline |
| `POST` | `/api/v1/posts` | post | `Idempotency-Key` header required |
| `GET/PATCH/DELETE` | `/api/v1/posts/{id}` | post | Visibility-checked |
| `GET` | `/api/v1/feed/home?cursor=&limit=` | feed | Cursor feed, 20 default / 50 max |
| `PUT/DELETE` | `/api/v1/posts/{id}/like` | interaction | Idempotent like/unlike |
| `GET/POST` | `/api/v1/posts/{id}/comments` | interaction | Comments with pagination |
| `POST` | `/api/v1/media` | media | Multipart image upload, `purpose=POST|AVATAR` |
| `GET` | `/api/v1/media/{id}` | media | Visibility-checked WebP bytes |
| `POST` | `/api/v1/reports` | moderation | Report a post |
| `GET` | `/api/v1/moderation/reports` | moderation | Moderator/ADMIN only |
| `POST` | `/api/v1/moderation/reports/{id}/resolve` | moderation | `HIDE`, `DISMISS`, ... |
| `POST` | `/api/v1/moderation/posts/{id}/hide` | moderation | Hide with audit entry |
| `POST` | `/api/v1/moderation/posts/{id}/restore` | moderation | Restore with audit entry |

Internal endpoints are under `/internal/*`, require `X-Internal-Token`, and are blocked
at the gateway.

---

## The feed

The home feed is **fan-out on read** with a Redis candidate cache:

1. The feed service reads the viewer's following set from a local
   `FOLLOWING_PROJECTION` read model.
2. It asks post-service for candidate posts (`created_at DESC, post_id DESC`) using the
   opaque cursor. The cursor encodes `(created_at, post_id)` and is HMAC-signed.
3. For the **first page only**, candidate IDs and the next cursor are cached in Redis for
   30 seconds. Post bodies, authors and interaction counts are never cached.
4. Every response revalidates visibility against post-service (author status, block
   relationships). If visibility cannot be established, the request fails closed with
   `503` rather than leaking a post.
5. Posts are hydrated in batch from post-service, authors from user-service, and
   interaction summaries from interaction-service.
6. If Redis is unavailable, the service falls back to SQL; a cache failure never fails
   the feed.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant F as feed-service
    participant DB as feed DB
    participant R as Redis
    participant P as post-service
    participant U as user-service
    participant I as interaction-service

    C->>F: GET /feed/home?cursor=...
    F->>DB: read FOLLOWING_PROJECTION(viewer)
    alt first page and cache hit
        F->>R: GET feed:first:{viewer}:{limit}
        R-->>F: candidate IDs + next cursor
    else miss / later page
        F->>P: GET /internal/posts/candidates
        P-->>F: ordered post IDs
        F->>R: SETEX candidate cache (30s, first page)
    end
    F->>P: POST /internal/posts/visibility/batch
    alt post-service unavailable
        P-->>F: 5xx / timeout
        F-->>C: 503 SERVICE_UNAVAILABLE (fail closed)
    else visible subset
        P-->>F: allowed IDs
        F->>P: POST /internal/posts/batch
        F->>U: POST /internal/profiles/batch
        F->>I: POST /internal/interactions/summaries
        F-->>C: items + next_cursor
    end
```

The ordering key is strictly `(created_at DESC, post_id DESC)`, so two posts created in
the same microsecond cannot be skipped or duplicated across pages.

---

## Events and reliability

Every state change writes a domain event to an `OUTBOX_EVENTS` row **in the same
transaction** as the business change. A background relay publishes pending rows to a
durable RabbitMQ topic exchange (`brief.events`). Consumers use durable queues, manual
acks, a dead-letter exchange/queue, and a `PROCESSED_EVENTS` table so delivery is
at-least-once and handlers are idempotent.

```mermaid
sequenceDiagram
    autonumber
    participant API as post-service API
    participant DB as brief_post_db
    participant Relay as Outbox relay
    participant MQ as RabbitMQ
    participant Feed as feed-service consumer
    participant Int as interaction-service consumer

    API->>DB: BEGIN; INSERT post; INSERT outbox(POST_CREATED); COMMIT
    Relay->>DB: SELECT pending outbox rows (SKIP LOCKED)
    Relay->>MQ: publish POST_CREATED (persistent)
    MQ-->>Relay: publisher confirm
    Relay->>DB: mark published
    MQ->>Feed: POST_CREATED
    Feed->>Feed: update read model in transaction; record PROCESSED_EVENTS
    Feed-->>MQ: ack
    MQ->>Int: POST_CREATED
    Int-->>MQ: ack (idempotent)
    Note over MQ,Feed: handler failure → nack requeue → retries → DLQ
```

| Event | Produced by | Consumed by | Effect |
| --- | --- | --- | --- |
| `USER_CREATED` | auth | user | Create/update the profile projection |
| `USER_FOLLOWED` / `USER_UNFOLLOWED` | social | feed | Update `FOLLOWING_PROJECTION`, invalidate caches |
| `USER_BLOCKED` / `USER_UNBLOCKED` | social | feed | Invalidate both viewers' cached candidates |
| `POST_CREATED` | post | feed | Invalidate followers' first-page caches |
| `POST_DELETED` | post | feed, interaction, moderation | Remove from read models/history |
| `POST_HIDDEN` / `POST_RESTORED` | post | feed | Invalidate author/follower caches |

**Why the feed still works without events:** the projection is refreshed from
social-graph when stale (60s TTL), so a lost `USER_FOLLOWED` event delays but never
permanently breaks the feed. The feed also revalidates visibility on every request, so a
missed invalidation cannot expose a hidden or blocked post.

Local development replaces RabbitMQ with an HTTP fan-out (`EVENT_TRANSPORT=http`) that
posts the same envelope to each consumer's `/internal/events` with the internal token.
The outbox, retries and idempotency are unchanged.

---

## Security model

- **Passwords:** Argon2id (`argon2-cffi`), never logged, minimum length enforced by
  Pydantic.
- **Access tokens:** JWT HS256, short-lived, validated for signature, `iss`, `aud`,
  `exp`, `iat`, subject and role. Every service validates independently.
- **Refresh tokens:** random 256-bit values, only hashes stored, delivered in an
  httpOnly `brief_refresh` cookie scoped to `/api/v1/auth`, `SameSite=Lax`,
  `Secure` in production. Rotation on every refresh; replay of a rotated token revokes
  all of the user's sessions.
- **CSRF:** refresh and logout require `X-Requested-With: brief`, which cross-site forms
  cannot set.
- **Account lifecycle:** optional email verification, single-use password reset that
  revokes every session, and per-account lockout after five failed logins for 15 minutes.
  Reset/verification links are random, stored hashed and expire.
- **Authorization:** every query is scoped by the authenticated user. Posts enforce
  ownership for edit/delete and visibility for reads. Blocks are checked in both
  directions. Moderator routes require `MODERATOR`/`ADMIN`.
- **Internal calls:** `/internal/*` requires `X-Internal-Token`; NGINX returns 404 for
  that namespace. Internal endpoints never accept public user input as authority.
- **Uploads:** size and MIME allow-list checked, Pillow decodes and re-encodes to WebP
  (stripping payloads), random object keys, no original filename exposure. Optional
  ClamAV `INSTREAM` scanning fails closed when configured but unreachable.
- **Media access:** delivery rechecks post visibility; anonymous access is allowed only
  for `POST` media attached to an `ACTIVE` post.
- **Cursors:** HMAC-signed; tampering returns `400 INVALID_CURSOR`.
- **Headers:** gateway sets `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy`, `Permissions-Policy`; request IDs are propagated end to end. The
  Caddy overlay adds HSTS and redirects HTTP to HTTPS.
- **Secrets:** no secrets in code or images; `.env` is git-ignored and `.env.example`
  contains development-only placeholders. The production validator rejects those
  placeholders.

```mermaid
sequenceDiagram
    autonumber
    participant SPA
    participant GW as gateway
    participant A as auth-service
    participant S as any service

    SPA->>GW: POST /api/v1/auth/login
    GW->>A: forward + X-Request-ID
    A-->>SPA: 200 access_token + Set-Cookie: brief_refresh (httpOnly)
    SPA->>GW: GET /api/v1/feed/home (Bearer)
    GW->>S: forward Authorization
    S->>S: verify signature, iss, aud, exp; load principal
    S-->>SPA: 200 feed
    SPA->>GW: POST /api/v1/auth/refresh (cookie + X-Requested-With)
    GW->>A: forward cookie + header
    A->>A: verify CSRF header, rotate refresh hash, detect reuse
    A-->>SPA: new access_token + rotated cookie
```

---

## Moderation

Any authenticated user can report a post. Moderators and admins see a queue, resolve
reports by hiding/dismissing, and can hide or restore posts directly. Every action is
written to an immutable audit table with the moderator, reason and timestamp. The
report stores a snapshot of the post so the decision remains explainable after the post
changes.

```mermaid
sequenceDiagram
    autonumber
    participant U as Reporter
    participant M as moderation-service
    participant DB as brief_moderation_db
    participant P as post-service
    participant F as feed-service
    participant Mod as Moderator

    U->>M: POST /reports {post_id, reason, details}
    M->>P: GET /internal/posts/detail/{post_id}
    P-->>M: post snapshot
    M->>DB: INSERT report (PENDING, snapshot)
    Mod->>M: GET /moderation/reports?status=PENDING
    M-->>Mod: queue
    Mod->>M: POST /moderation/reports/{id}/resolve {action: HIDE}
    M->>P: POST /internal/posts/{id}/status {status: HIDDEN}
    P->>P: update post + outbox POST_HIDDEN
    M->>DB: report RESOLVED + audit action
    P-->>F: POST_HIDDEN event
    F->>F: invalidate caches
    Note over F: visibility revalidation hides it immediately,<br/>even before the event arrives
```

Hiding is reversible: `POST /moderation/posts/{id}/restore` sets `ACTIVE` and emits
`POST_RESTORED`. Visibility is always derived from the post row, so there is no separate
"shadow" state to drift.

---

## Testing

Tests are real and were run in this environment. They are not aspirational.

| Suite | Command | Result |
| --- | --- | --- |
| auth-service | `cd services/auth-service; ..\..\.venv\Scripts\python.exe -m pytest` | **17 passed** |
| user-service | same pattern | **9 passed** |
| social-graph-service | same pattern | **9 passed** |
| post-service | same pattern | **11 passed** |
| feed-service | same pattern | **13 passed** |
| interaction-service | same pattern | **10 passed** |
| media-service | same pattern | **11 passed** |
| moderation-service | same pattern | **9 passed** |
| Frontend unit/component | `cd frontend; npm run test` | **12 passed** (3 files) |
| Frontend type-check + build | `cd frontend; npm run build` | **passes** |
| Browser end-to-end | `cd frontend; npm run e2e` | **2 passed** |
| Full-stack HTTP smoke | `.\.venv\Scripts\python.exe scripts\smoke_test.py` | **passes** |
| MySQL migrations | `alembic upgrade head` per service against MySQL 8.0.42 | **all 8 applied** |

The smoke test exercises real HTTP across all eight services: health, registration and
profile projection, search, idempotent publishing, follows, feed hydration, idempotent
likes, comments, media upload/WebP delivery, blocks removing posts from the feed,
reports and moderation hide/restore, session listing, refresh rotation with CSRF, and
post deletion. The backend suite is **89 tests** across the eight services; the frontend
adds 12 unit/component tests and 2 Playwright journeys.

Backend tests use an isolated SQLite database per test run, `ENVIRONMENT=test`,
`EVENT_TRANSPORT=disabled`, and fake HTTP clients for downstream services. They cover
authorization failures, visibility/block rules, cursor tampering, idempotency conflicts,
rate-limit-adjacent validation, and event handler idempotency.

Playwright covers the critical reader journey against the running local stack:
anonymous landing/redirect, registration, publishing, liking, opening the post and
commenting. It is configured in `frontend/playwright.config.ts`.

Run everything (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-tests.ps1
```

---

## Monitoring

Every service exposes `/health` (liveness), `/ready` (dependency readiness) and
`/metrics` (Prometheus). The shared metrics include request counts/latency/errors,
database pool state, outbox backlog, events published/consumed/failed, cache
hit/miss/invalidate, media uploads and moderation queue depth.

```mermaid
graph LR
    Prom["Prometheus<br/>15s scrape"] -->|"brief_http_*"| Graf["Grafana<br/>Brief — Platform Overview"]
    Prom -->|"brief_outbox_pending_events"| Graf
    Prom -->|"brief_events_consumed_total"| Graf
    Prom -->|"brief_moderation_pending_reports"| Graf
    Prom -->|"alerts.yml"| AM["Alert rules<br/>down · 5xx · p95 · outbox · DLQ · moderation backlog"]
```

Provisioned dashboards and alerts live in `infra/prometheus`, `infra/alertmanager` and
`infra/grafana`. Prometheus forwards firing alerts to Alertmanager. The shipped receiver
has no notification integration, so alerts are visible but not paged until you add an
email, Slack, PagerDuty or webhook receiver. The gateway deliberately does not expose
`/metrics` publicly; Prometheus scrapes services directly on the Compose network.

---

## Repository layout

```
brief/
├── docker-compose.yml
├── docker-compose.prod.yml   # Caddy TLS edge + loopback-only infrastructure
├── .env.example
├── README.md
├── docs/                     # deeper design notes
├── deploy/                   # Caddyfile for the production overlay
├── gateway/                  # NGINX config + SPA image
├── infra/
│   ├── mysql/init/           # databases and least-privilege users
│   ├── prometheus/           # scrape config + alert rules
│   ├── alertmanager/         # alert routing (add a receiver to get paged)
│   └── grafana/              # datasource, dashboard provisioning
├── scripts/                  # local runner, tests, smoke, seed, env generator, backups
├── shared/python/brief_common/
├── services/
│   ├── auth-service/
│   │   ├── app/              # config, models, schemas, router, clients, events
│   │   ├── alembic/          # its own migration history
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   ├── entrypoint.sh
│   │   └── requirements.txt
│   ├── user-service/
│   ├── social-graph-service/
│   ├── post-service/
│   ├── feed-service/
│   ├── interaction-service/
│   ├── media-service/
│   └── moderation-service/
└── frontend/
    ├── src/{api,components,views,stores,router,utils,test}
    ├── e2e/
    └── playwright.config.ts
```

---

## Known limitations

These are deliberate boundaries, not hidden gaps:

- **Docker Compose was not executed here.** Docker was unavailable; Compose, NGINX,
  Caddy, Alertmanager, ClamAV and the MinIO/S3 path are written and reviewed but not run.
  The local SQLite + HTTP fan-out path, real MySQL migrations and the full HTTP smoke
  journey were verified.
- **Redis/RabbitMQ are not exercised locally.** The feed cache and SQL fallback are unit
  tested; RabbitMQ publishing/consuming is implemented but was only exercised through the
  HTTP transport. Before production, run a broker integration test and a poison-message
  DLQ drill.
- **HS256, not RS256.** Simpler for a reference stack. Rotating to asymmetric keys is a
  configuration change in `brief_common.security`, not an architectural one.
- **Email verification and reset are optional.** They are implemented, but the local demo
  defaults to immediate registration and `EMAIL_TRANSPORT=log`; production requires SMTP.
  MFA is not implemented.
- **Single-region, single-writer outbox.** The relay is designed for horizontal scaling
  with `SKIP LOCKED`, but no multi-region or exactly-once claim is made. Semantics are
  at-least-once with idempotent consumers.
- **Search is a SQL `LIKE`.** Fine at this scale; a dedicated index (OpenSearch/Meilisearch)
  would be the next step.
- **No notifications service.** Likes/comments do not produce notifications yet.
- **Media is validated and re-encoded; malware scanning is opt-in.** Start ClamAV and set
  `CLAMAV_HOST` before accepting untrusted public uploads at scale. Image-content
  moderation is not implemented.
- **Rate limits are per-IP at the gateway.** Authenticated per-user quotas would need a
  shared Redis counter rather than NGINX's local zone.
- **Alerting is wired but not delivered.** Add a receiver to
  `infra/alertmanager/alertmanager.yml`; the default route intentionally does nothing.
- **Backups are scripted but not scheduled.** Use `scripts/backup.ps1`/`.sh` with your
  scheduler, replicate off-host and run a restore drill.
