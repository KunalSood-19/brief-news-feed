# Testing

Every number below was produced by running the suite in this repository. Nothing is
reported as passing without a run.

## Summary

| Suite | Tests | Command |
| --- | --- | --- |
| auth-service | 17 | `cd services/auth-service; ..\..\.venv\Scripts\python.exe -m pytest` |
| user-service | 9 | same, in `services/user-service` |
| social-graph-service | 9 | same |
| post-service | 11 | same |
| feed-service | 13 | same |
| interaction-service | 10 | same |
| media-service | 11 | same |
| moderation-service | 9 | same |
| Frontend unit/component | 12 | `cd frontend; npm run test` |
| Frontend build | — | `cd frontend; npm run build` |
| Playwright e2e | 2 | `cd frontend; npm run e2e` (stack must be running) |
| Full-stack smoke | — | `.\.venv\Scripts\python.exe scripts\smoke_test.py` (stack must be running) |

That is **89 backend tests**, 12 frontend unit/component tests, 2 Playwright journeys
and the full HTTP smoke test. The final `scripts/run-tests.ps1 -Stack` run exited zero.

Run all backend and frontend checks:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-tests.ps1
```

Add `-Stack` to include Playwright and the HTTP smoke test (requires a running stack).

## Backend harness

Each service has its own `tests/conftest.py` that:

- sets `ENVIRONMENT=test`, `EVENT_TRANSPORT=disabled`, `DATABASE_URL=sqlite:///...` and
  test secrets **before** importing `app.main`
- creates the schema with `Base.metadata.create_all`
- overrides `get_db_session` with a transactional test session
- installs fake downstream clients (`FakePostService`, `FakeUserService`, ...) on
  `app.state`
- provides `auth_headers(user_id, role)` and `internal_headers()` helpers

Tests exercise the real FastAPI routers, Pydantic validation, SQLAlchemy models and the
outbox writers. Only network boundaries are faked.

## What is covered

### auth-service
Registration + profile saga + `USER_CREATED` outbox row, duplicate email/username,
weak-password validation, login success/failure, JWT claims, refresh rotation and reuse
detection, CSRF requirement, logout revocation, authenticated `/me`, session listing and
revocation, internal endpoint token requirement, moderator role reflected in new tokens,
consistent 404 envelope, email verification (required and skipped), resend, password
reset with session revocation, and per-account login lockout.

### user-service
Idempotent internal profile upsert, profile update + event, avatar ownership/purpose
validation, auth and block-aware profile reads, search filtering blocked users and
marking follows, suggestions excluding self/followed/blocked, batch ordering and missing
profiles, `USER_CREATED` projection deduplication, internal token requirement.

### social-graph-service
Idempotent follow and self-follow rejection, follow/unfollow events, block severing
follows both ways and preventing follows, self-block rejection, follower/following
pagination, blocked users hidden from lists, batch status and counts, bidirectional block
check, internal token requirement.

### post-service
Create validation/auth, idempotent create and replay header, invalid idempotency keys,
media ownership/purpose/single-use, update/delete ownership + events, visibility by
status and blocks, batch visibility filtering, moderation status transitions + events,
stable cursor pagination for author timelines, internal candidates filtering, internal
token requirement.

### feed-service
Auth requirement, self + following feed hydration, stable cursor pagination, visibility
revalidation and fail-closed 503, cache hits still revalidating visibility, Redis failure
falling back to SQL, author/interaction degradation, follow/unfollow and block event
effects on projection/cache, post-created invalidation, projection refresh from
social-graph, projection fallback when social-graph is down, internal event token.

### interaction-service
Auth requirement, idempotent likes with one event, hidden-post 404, comment
create/list/pagination, empty comment rejection, ownership + moderator delete, batched
viewer-aware summaries, `POST_DELETED` cleanup, visibility failure 503, internal token.

### media-service
Auth requirement, WebP transcode and owner delivery, pending post media private to the
owner, avatar square crop + public access, attached media visibility revalidation,
invalid payload rejection, attach ownership/purpose/single-use, detach/delete rules,
internal metadata token, malware-scanner rejection, and fail-closed behaviour when the
scanner is unreachable.

### moderation-service
Report creation snapshot + idempotency, visible-post/reason validation, moderator-only
queue with reporter hydration, resolve → hide + audit, dismiss/restore, post-service
failure leaving the report pending, direct hide/restore + audit, `POST_DELETED`
dismissing pending reports, queue pagination.

## Frontend tests

- `time.test.ts` — relative/absolute time and compact counts under fake timers.
- `FollowButton.test.ts` — follow, failed unfollow rollback, anonymous redirect, hidden on
  own profile.
- `PostCard.test.ts` — render, optimistic like confirmed by the server, rollback on
  failure, unlike.

`MediaImage.vue` fetches media through axios as a blob so the bearer token is applied;
component tests stub the API layer.

## Playwright

`frontend/e2e/critical-journeys.spec.ts` runs against the real stack:

1. Anonymous landing page; `/settings` redirects to `/login`.
2. Register a unique account, publish a post, like it (assert `aria-pressed`), open the
   post, add a comment and see it.

The config starts the Vite dev server automatically unless `BRIEF_E2E_BASE_URL` is set.

## Smoke test

`scripts/smoke_test.py` registers three users, promotes a moderator via SQLite,
then verifies over HTTP:

- all eight health endpoints
- profile projection, profile edit, search
- idempotent post publishing (201 then 200 + `X-Idempotent-Replay`)
- follow → feed contains the followed author's post
- idempotent like, comment create/list/delete
- feed hydration includes interaction counts
- PNG upload → WebP delivery through visibility checks
- block removes posts from the feed; unblock restores the ability to follow
- report → moderator queue → resolve with HIDE → post 404 → restore → post 200
- session listing, refresh rotation with CSRF header, logout
- post deletion

It exits non-zero on the first failed assertion and prints each verified behaviour.

## Not covered here

- Docker Compose, NGINX, Caddy, Redis, RabbitMQ, MinIO, Alertmanager and ClamAV
  integration (Docker unavailable in the build environment). The feed cache and SQL
  fallback are unit tested; RabbitMQ publish/consume is exercised only through the HTTP
  transport, and the ClamAV client is tested with fakes, not a live clamd.
- Load, soak and chaos testing.
- Image-content moderation (CSAM/hash matching).
- Real SMTP delivery. Email flows are tested with a monkeypatched sender.
- Backup/restore execution against Compose; the scripts are reviewed but not run here.
