# Deployment readiness

Short answer: the application is **runnable and verified locally**, and the Compose
definition plus TLS/alerting/backup paths are complete, but the Compose stack has **not
been executed in this environment** (Docker was unavailable). Treat the first Compose run
as a staging exercise, not a production launch.

This checklist separates "should work" from "must do before real users".

## Before the first `docker compose up`

1. **Generate a `.env` with fresh secrets**

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\generate-env.ps1
   ```

   On macOS/Linux use `./scripts/generate-env.sh`. The script replaces the example
   secrets, creates eight random MySQL application passwords, writes matching
   `*_DATABASE_URL` values, and emits a git-ignored
   `infra/mysql/init/02-generated.sql` so the users created on first boot match `.env`.
   `Copy-Item .env.example .env` still works, but every example secret must be replaced or
   the production validator will refuse to start.

2. **Keep database credentials in sync.** The generated init SQL handles a fresh MySQL
   volume. The init scripts do **not** re-run on an existing volume: recreate it
   (`docker compose down -v`) or alter the users manually after rotating passwords.

3. **Leave `ENVIRONMENT=development` for a local HTTP run.** Set it to `production` only
   when the gateway is behind TLS, because the refresh cookie is `Secure` in production
   and the config validator requires an HTTPS `PUBLIC_BASE_URL`. The Caddy overlay below
   supplies that TLS edge.

4. **Review exposed ports.** The base Compose file publishes MySQL 3306, RabbitMQ 15672,
   MinIO 9000/9001, Prometheus 9090, Alertmanager 9093, Grafana 3000 and the gateway
   8080. The production overlay binds every infrastructure port to `127.0.0.1` and makes
   only 80/443 public.

5. **Decide on malware scanning.** Uploads are re-encoded to WebP but are only scanned
   when `CLAMAV_HOST` is set. For public traffic start the optional scanner:

   ```powershell
   docker compose --profile security up -d clamav
   ```

   then set `CLAMAV_HOST=clamav` in `.env` and recreate `media-service`. The first
   signature download can take several minutes.

6. **Check disk and memory.** MySQL, RabbitMQ, MinIO, Prometheus, Grafana and eight Python
   services need roughly 4 GB RAM and several GB of disk. ClamAV adds ~1 GB RAM.

## First run

```powershell
docker compose up --build
docker compose ps
```

Wait for every health check to become `healthy`, then:

```powershell
# Liveness through the gateway
curl.exe http://localhost:8080/health
# A real API response
curl.exe http://localhost:8080/api/v1/auth/me
# Expect 401 with the standard error envelope
```

Open <http://localhost:8080>, register, publish, follow a second account, like and
comment. The HTTP smoke test targets service ports directly, so it is intended for the
local runner, not Compose.

If something fails, inspect in this order:

```powershell
docker compose ps
docker compose logs --tail=100 mysql
docker compose logs --tail=100 auth-service
docker compose logs --tail=100 gateway
```

Common first-run issues:

| Symptom | Likely cause |
| --- | --- |
| Services restart-loop on startup | MySQL not healthy yet; check `mysql` logs and volume permissions |
| `Access denied for user 'brief_*'` | `.env` DB password differs from the generated SQL, or the volume predates it |
| Gateway returns 502 | A dependency health check failed; `docker compose ps` shows which |
| Media uploads 503 | MinIO not healthy, `minio-init` did not complete, or ClamAV is configured but still updating |
| Feed always misses cache | `REDIS_URL` wrong or Redis password mismatch |
| Refresh fails over plain HTTP | `ENVIRONMENT=production` on a non-TLS deployment |
| Production config error at boot | A placeholder secret, SQLite URL or HTTP origin survived from the example file |

## Production edge (TLS, private infrastructure)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\generate-env.ps1 `
  -Production -Domain brief.example.com -Force

# Fill SMTP_HOST, SMTP_USERNAME and SMTP_PASSWORD in .env first.
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

The overlay adds **Caddy**, which obtains and renews a Let's Encrypt certificate for
`BRIEF_DOMAIN`, redirects HTTP to HTTPS, sets HSTS and proxies to the internal gateway.
It also binds MySQL, RabbitMQ, MinIO, Prometheus, Alertmanager and Grafana to loopback.
DNS for the domain must point at the host and ports 80/443 must be reachable for the ACME
challenge.

For a local TLS rehearsal set `BRIEF_DOMAIN=localhost`; Caddy uses its internal CA and
the browser warns until you trust it. The overlay needs Compose v2.24+ for `!reset` /
`!override`.

Production email verification is enabled by the generator
(`REQUIRE_EMAIL_VERIFICATION=true`, `EMAIL_TRANSPORT=smtp`). A registration then returns
`status: verification_required` and login is blocked until the emailed link is opened.
The SMTP block must be filled in or the config validator refuses to start. Production
always requires SMTP so password-reset mail is deliverable even if verification is
disabled.

## Operations

### Backups

`scripts/backup.ps1` (or `backup.sh`) dumps all eight databases with
`--single-transaction`, mirrors the MinIO bucket, and writes a manifest under
`.local/backups/<timestamp>`. `scripts/restore.ps1` / `restore.sh` restores the same
layout. Stop the application services first. Run a restore drill on staging and verify
`/health` plus a feed read before relying on it.

Redis is disposable (candidate cache only). RabbitMQ queues are durable, but the outbox
is the source of truth; prefer replaying the outbox over restoring broker state.

### Alerts

Prometheus loads `infra/prometheus/alerts.yml` and sends to Alertmanager at
<http://localhost:9093>. The shipped Alertmanager config has a **default receiver with no
notification integration**: alerts are visible in the UI but nobody is paged. Add an
email, Slack, PagerDuty or webhook receiver as documented at the top of
`infra/alertmanager/alertmanager.yml` before going live.

### Migrations

Each service runs `alembic upgrade head` in its entrypoint and waits for MySQL. MySQL
does not have transactional DDL, so every `alembic/env.py` takes a
`GET_LOCK('brief_migration_<service>', 60)` advisory lock and explicitly commits the
version row. This makes concurrent replicas of the same service safe; it does not make
schema changes backward compatible. Use expand/contract changes for zero-downtime
deploys.

## Before production

### Required

- **TLS** at the edge. The Caddy overlay is provided; a load balancer or reverse proxy in
  front of the gateway is equally valid. Set `ENVIRONMENT=production` and an HTTPS
  `PUBLIC_BASE_URL`.
- **Secrets** from a secret manager or the generated `.env`, not example values. Rotate
  all credentials and keep them out of the repository.
- **Database backups** with restore drills. Test that a restored feed database plus a
  healthy social-graph converges.
- **Queue operations:** dashboards/alerts for outbox backlog and DLQ depth; a documented
  replay procedure (see `docs/events.md`).
- **Object storage:** a real S3 bucket with versioning/lifecycle, not the Compose MinIO
  volume.
- **Resource limits** and restart policies reviewed per service.
- **Rate limits** tuned for real traffic; per-IP NGINX zones are per gateway instance.
- **Alert delivery** configured in Alertmanager and tested (force an alert).

### Strongly recommended

- Run at least two replicas of stateless services; switch the outbox relay to
  `FOR UPDATE SKIP LOCKED` before scaling relay replicas.
- Enable ClamAV (`--profile security`) or an external scanner and monitor
  `SCAN_UNAVAILABLE` responses.
- Add a staging environment identical to production and run the full smoke test plus a
  load test there.
- Add distributed tracing (OpenTelemetry) using the existing request/correlation IDs.
- Replace HS256 with RS256/JWKS if tokens leave your trust boundary.
- Add MFA and a transactional-email provider with bounce handling.
- Add a WAF/bot protection layer in front of `/api/v1/auth/*`.
- Add per-authenticated-user quotas (needs a shared counter such as Redis).

### Explicitly not done

- Docker Compose, NGINX, Redis, RabbitMQ, MinIO, Caddy and ClamAV were **not executed**
  while building this repository. The Compose/TLS/alerting files are reviewed but require
  a staging run.
- No load, soak, failover or penetration testing has been performed.
- No image-content moderation (CSAM/hash matching). ClamAV signature scanning is optional
  and must be enabled.
- No zero-downtime migration strategy; migrations run at container start and are
  additive-only in this version.
- No automated restore verification or off-host backup replication.

## Verdict

| Use | Ready? |
| --- | --- |
| Local demo / portfolio review | **Yes** |
| Staging deployment to validate Compose/TLS/backups | **Yes, with the pre-flight checklist** |
| Public production with real users | **Not yet** — complete the required hardening above, run a restore drill and prove alert delivery on staging |
