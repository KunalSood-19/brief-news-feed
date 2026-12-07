# Operations

## Local process model

`scripts/run-local.ps1` starts eight Uvicorn processes on ports 8001–8008 with:

- one SQLite file per service in `.local/data/`
- `EVENT_TRANSPORT=http` with an explicit subscriber list
- local filesystem media in `.local/media/`
- Redis and RabbitMQ disabled
- stdout/stderr logs in `.local/logs/`
- PIDs in `.local/pids.json` for `scripts/stop-local.ps1`

The frontend dev server runs separately on 5173 and proxies `/api/v1` to those ports.

## MySQL

Docker Compose creates the databases and users from
`infra/mysql/init/01-databases.sql` on first boot. For an existing MySQL server:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap-mysql.ps1 -Port 3307
```

Then set each `DATABASE_URL`, for example:

```
mysql+pymysql://brief_feed:brief_feed_dev_pw@127.0.0.1:3307/brief_feed_db?charset=utf8mb4
```

Each service runs `alembic upgrade head` in its entrypoint. Migrations are per service and
must never reference another service's tables.

### MySQL dialect notes

- Timestamps are `DATETIME(6)` with `DEFAULT CURRENT_TIMESTAMP(6)` so microsecond
  ordering is preserved. The migrations select the correct default per dialect.
- `TEXT` columns cannot have a literal default in MySQL; the moderation `details`
  column relies on the application default instead.
- `JSON` is used for event payloads and moderation snapshots.

## Health and readiness

- `GET /health` — liveness, no dependencies. Used by container health checks.
- `GET /ready` — checks the database (and any configured dependency); returns `503` with
  `{"status":"degraded"}` when a check fails.
- `GET /metrics` — Prometheus exposition. Not exposed through the gateway.

## Metrics worth alerting on

| Metric | Meaning |
| --- | --- |
| `brief_http_requests_total{service,route,status}` | traffic by route/status |
| `brief_http_request_duration_seconds_bucket` | latency histogram (p95 alert) |
| `brief_http_errors_total` | 5xx responses |
| `brief_outbox_pending_events` | unpublished events (backlog alert) |
| `brief_events_consumed_total{result}` | processed / duplicate / ignored |
| `brief_event_failures_total` | handler and publish failures |
| `brief_cache_events_total{result}` | feed cache hit/miss/invalidate/error |
| `brief_feed_generation_seconds` | server-side feed assembly time |
| `brief_moderation_pending_reports` | queue depth |
| `brief_db_pool_checked_out` | connection saturation |

Provisioned alerts: service down (2m), 5xx rate, p95 > 1.5s, outbox backlog > 100,
event failures, moderation backlog > 50.

## Runbooks

### Outbox backlog grows

1. Check `brief_outbox_pending_events` and service logs for `event_publish_failed`.
2. Verify broker health and credentials (`RABBITMQ_URL`), network policy, and that the
   exchange exists.
3. If the broker was down, the relay drains automatically with exponential backoff
   (max 5 minutes between attempts).
4. If a single payload is poisonous, inspect `last_error`; fix the producer or publish a
   corrected event, then mark the row published manually only with a written reason.

### Messages in a DLQ

1. Read the message in RabbitMQ management (`brief.{consumer}.dlq`).
2. Identify the handler failure in the consumer logs by `event_id`.
3. Fix the handler, redeploy, and republish the envelope to `brief.events` with the same
   `event_id`; the processed-event ledger prevents double effects.
4. If the event is obsolete, discard it and record why.

### Feed returns 503

The feed fails closed when post-service visibility cannot be confirmed. Check
post-service `/ready`, its database connectivity, and gateway timeouts. Do not bypass
visibility to restore the feed.

### Redis outage

The feed falls back to SQL automatically. Expect higher latency; no action is required
beyond restoring Redis. Cache keys use the `brief:feed:v1` prefix and expire in 30s, so
there is no manual flush needed.

### Migration failure on deploy

The entrypoint stops the container if `alembic upgrade head` fails. Inspect the failing
revision against the actual schema; never edit an already-applied revision in place — add
a new one. For local recovery, delete the SQLite file or restore the MySQL backup.

## Backup and restore

Use the provided scripts rather than ad-hoc dumps:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -OutDir D:\brief-backups
powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -BackupDir .local\backups\20261207-120000
```

- The backup dumps all eight databases with `--single-transaction`, mirrors the MinIO
  bucket and writes a manifest. Restore the whole set together for a coherent
  cross-service snapshot; otherwise expect temporary projection lag, which the feed
  repairs from social-graph.
- Stop the application services before restoring so they do not write during the
  operation. MySQL and MinIO stay up.
- MinIO versioning is enabled by `minio-init`; the script mirrors the bucket off-host.
  For production, replicate to a separate failure domain.
- Redis is disposable (candidate cache only); never restore it as a source of truth.
- RabbitMQ: queues are durable, but the outbox is the source of truth for unpublished
  events. Prefer draining the outbox over restoring broker state.
- Run a restore drill on staging and verify `/health` plus a feed read afterwards.

## Account email

`EMAIL_TRANSPORT=log` writes verification and reset links to the auth-service log; it is
the development default. With `EMAIL_TRANSPORT=smtp`, the service connects to
`SMTP_HOST:SMTP_PORT` (STARTTLS by default) using `SMTP_USERNAME` / `SMTP_PASSWORD`.

- Verification links expire after `VERIFICATION_TOKEN_TTL_HOURS`; reset links after
  `PASSWORD_RESET_TOKEN_TTL_MINUTES`.
- A user who did not receive mail can call `/auth/resend-verification` (rate limited at
  the gateway).
- To rotate the SMTP credential, update `.env` and recreate `auth-service`.
- Delivery failures are logged; they do not roll back the account. Check the auth-service
  logs for `email_delivery_failed` before assuming a user received a message.

## Alerts and on-call

Prometheus evaluates `infra/prometheus/alerts.yml` and forwards firing alerts to
Alertmanager (`:9093`). The default receiver in `infra/alertmanager/alertmanager.yml` has
no integration, so alerts are only visible in the UI. Add an email, Slack, PagerDuty or
webhook receiver and set `route.receiver` before relying on alerts.

Test delivery by temporarily lowering an alert threshold or stopping a service; confirm
the alert appears in Alertmanager and reaches the configured receiver, then restore the
rule.

## Migration failure on deploy

The entrypoint stops the container if `alembic upgrade head` fails. Each `env.py` holds a
MySQL `GET_LOCK` advisory lock so two replicas do not migrate concurrently, and commits
the `alembic_version` row explicitly because MySQL DDL is non-transactional. Inspect the
failing revision against the actual schema; never edit an already-applied revision in
place — add a new one. For local recovery, delete the SQLite file or restore the MySQL
backup.

- Increase service replicas behind the gateway; all services are stateless.
- Move the outbox relay selection to `FOR UPDATE SKIP LOCKED` before running multiple
  relay instances.
- Give feed and media their own Redis/MinIO capacity; they are the read-heavy paths.
- Add a read replica per service if needed — never share a replica across services.
- Keep `MAX_CACHED_FOLLOWERS` in mind: a celebrity follow invalidates a bounded set of
  caches, which is a deliberate trade-off.

## Logs

JSON lines with `timestamp`, `level`, `service`, `message`, `request_id`,
`correlation_id`, `method`, `path`, `status`, `duration_ms`, and event fields where
relevant. The gateway logs JSON with request ID and duration. Correlate a user report by
`X-Request-ID` across both.
