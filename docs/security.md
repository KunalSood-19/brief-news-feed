# Security

This document describes the controls that are actually implemented. Anything not listed
here is absent, not implied.

## Credentials

- Passwords are hashed with **Argon2id** (`t=3, m=64 MiB, p=4, hash_len=32, salt_len=16`).
- A dummy hash is verified for unknown accounts so login timing does not reveal whether
  an email/username exists.
- `password_needs_rehash` is available for transparent upgrades on login.
- Password rules are enforced at the API boundary (length, letter + number). The frontend
  mirrors the rules for usability only.

## Access tokens

- HS256 JWT signed with `JWT_SECRET` (at least 48 characters in production; the shared
  settings reject shorter or placeholder values).
- Claims: `sub` (user id), `username`, `role`, `type=access`, `jti`, `iat`, `exp`,
  `iss`, `aud`.
- Every service validates signature, algorithm allow-list, issuer, audience, expiry,
  issued-at, subject and JWT ID. `type` must be `access`.
- Missing/invalid tokens return `401 UNAUTHORIZED` or `401 INVALID_TOKEN`;
  expired tokens return `401 TOKEN_EXPIRED`.
- Tokens are held in memory by the SPA, never in `localStorage`.

## Refresh sessions

- 384-bit random token (`secrets.token_urlsafe(48)`); only a SHA-256 hash is stored.
- Delivered as an httpOnly cookie named `brief_refresh`, scoped to `/api/v1/auth`,
  `SameSite=Lax`, `Secure` when not in development.
- Every refresh **rotates** the token. The previous row is marked rotated; presenting it
  again is treated as theft and revokes all of the user's live sessions.
- The `/sessions` endpoint lists sessions and marks the current one, so a user can see
  and revoke devices.
- `logout` revokes the current session; `logout-all` revokes everything.

## CSRF

Refresh, logout and logout-all require `X-Requested-With: brief`. Browsers do not allow
cross-site forms to set custom headers, and CORS does not allow arbitrary origins, so a
malicious site cannot drive these endpoints with the victim's cookie. The SPA's axios
client sets the header globally on auth calls.

## Account lifecycle

- **Email verification** is optional and off by default for the local demo. Set
  `REQUIRE_EMAIL_VERIFICATION=true` to make registration return
  `status: verification_required` and block login with `403 EMAIL_NOT_VERIFIED` until the
  link is opened. `ALLOW_UNVERIFIED_REGISTRATION` is the explicit alternative for
  production: it acknowledges open registration when verification is off. The two flags
  are mutually exclusive. Verification tokens are random, hashed at rest, single use and
  expire after `VERIFICATION_TOKEN_TTL_HOURS`.
- **Password reset** issues a single-use, hashed, expiring token through
  `POST /auth/forgot-password`; a successful reset revokes every live refresh session.
  The response is identical whether or not the address exists, so the endpoint is not an
  account oracle.
- **Login lockout** counts failures per account. After five consecutive failures the
  account is locked for 15 minutes and returns `429 ACCOUNT_LOCKED`. A successful login
  clears the counter.
- Email delivery is pluggable: `EMAIL_TRANSPORT=log` (development, link appears in the
  auth-service log) or `smtp` with STARTTLS and credentials. Production requires SMTP so
  reset and verification mail can actually be delivered.

## Uploads

- Multipart size capped by `MAX_UPLOAD_BYTES` (8 MiB default) and by
  `client_max_body_size` at the gateway.
- MIME allow-list: JPEG, PNG, WebP. The declared content type is advisory; Pillow must
  decode the bytes.
- Images are re-encoded to WebP. This strips EXIF, embedded scripts and most polyglot
  payloads rather than serving attacker-controlled bytes.
- Post images are resized within limits; avatars are center-cropped to a square.
- Object keys are random UUIDs; original filenames are not exposed.
- **ClamAV scanning is optional but wired in.** When `CLAMAV_HOST` is set, bytes are
  streamed to clamd (`INSTREAM`) before decoding. A positive match returns
  `422 MALWARE_DETECTED`. With `CLAMAV_FAIL_CLOSED=true` (default) an unreachable scanner
  returns `503 SCAN_UNAVAILABLE` rather than silently accepting the file. Start it with
  `docker compose --profile security up -d` and set `CLAMAV_HOST=clamav`, or point at an
  existing clamd. If no scanner is configured, the re-encode is the only content control.

## Authorization

- All business endpoints require `CurrentUser`. Only the account lifecycle endpoints are
  open: `/auth/register`, `/auth/login`, `/auth/verify-email`,
  `/auth/resend-verification`, `/auth/forgot-password` and `/auth/reset-password`.
- Ownership is checked in SQL queries scoped by `user_id`, not after loading.
- Post read/update/delete apply status and block checks. Hidden or deleted posts return
  `404` to non-moderators to avoid confirming existence.
- Blocks are bidirectional: if either side blocked the other, the content is hidden.
- Moderator routes require `role in {MODERATOR, ADMIN}`; the role comes from the verified
  token, not from a request body.
- Comment deletion is allowed for the author or a moderator.
- Media attachment validates owner, purpose and single use; delivery rechecks post
  visibility.

### Internal namespace

- `/internal/*` requires `X-Internal-Token` with a constant-time comparison.
- NGINX returns `404` for `/internal/*`, so the namespace is unreachable through the
  gateway even if a service were misconfigured.
- Internal endpoints accept identifiers, not trusted claims. They still re-check state
  where it matters (for example media delivery asks post-service whether the post is
  visible).

## Pagination and errors

- Cursors are HMAC-SHA256 signed. Tampering returns `400 INVALID_CURSOR`.
- Error responses use one envelope and never include stack traces, SQL, or secrets.
  `request_id` is always present for correlation.
- Logs are structured JSON and include request/correlation IDs. Passwords, tokens,
  cookies and image bytes are never logged.

## Transport and headers

- NGINX sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`,
  `Permissions-Policy: camera=(), microphone=(), geolocation=()`.
- `X-Request-ID` is accepted from clients or generated, then propagated.
- CORS is restricted to `CORS_ORIGINS`.

## Secret handling

- No secret is committed. `.env` is git-ignored; `.env.example` contains clearly labelled
  development values.
- `scripts/generate-env.ps1` creates fresh application and infrastructure secrets and
  writes a git-ignored MySQL init script so database users match `.env`.
- Docker images receive secrets only through environment variables at runtime.
- The production config validator refuses to start with placeholder/low-entropy secrets,
  SQLite, plain-HTTP origins, an in-process event transport or email settings that cannot
  deliver verification mail.
- For production, use a secret manager, rotate `JWT_SECRET`, `INTERNAL_TOKEN`,
  `CURSOR_SECRET`, database passwords and MinIO credentials, and terminate TLS at the edge.

## Known gaps

- HS256 only; no key rotation (`kid`) support. Moving to RS256/JWKS is a contained
  change in `brief_common.security`.
- No MFA.
- Lockout is per account and in-process (database-backed), so a distributed password
  spray across many accounts is only slowed by gateway and per-account limits.
- Gateway rate limits are per-IP and local to one NGINX instance; distributed quotas
  would need a shared store. There is no per-authenticated-user quota yet.
- ClamAV is optional and must be enabled; image-content moderation (CSAM/hash matching)
  is not implemented.
- Verification and reset emails are delivered over SMTP with STARTTLS; there is no
  bounce handling or dedicated transactional-email provider integration.
