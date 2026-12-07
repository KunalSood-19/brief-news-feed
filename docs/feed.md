# Feed design

The home feed is chronological, cursor-paginated and built with fan-out on read. There
is no ranking, no engagement score and no infinite session.

## Endpoint

```
GET /api/v1/feed/home?cursor=<opaque>&limit=20
Authorization: Bearer <access token>
```

- `limit`: 1–50, default 20. Values outside the range return `422 INVALID_LIMIT`.
- Response:

```json
{
  "items": [
    {
      "post_id": 42,
      "body": "…",
      "media_url": "/api/v1/media/…",
      "created_at": "2026-12-07T09:00:00.000000Z",
      "author": { "user_id": 7, "username": "ada", "display_name": "Ada", "profile_image_url": null },
      "interactions": { "likes_count": 3, "comments_count": 1, "liked_by_me": false },
      "is_own": false
    }
  ],
  "next_cursor": "eyJjcmVhdGVkX2F0Ijoi…",
  "cache_hit": false
}
```

`next_cursor` is `null` at the end. The client must treat it as opaque.

## Ordering and cursor

Ordering is strictly `(created_at DESC, post_id DESC)`. A keyset predicate is used, not
`OFFSET`:

```sql
WHERE author_id IN (:following, :viewer)
  AND status = 'ACTIVE'
  AND (created_at < :cursor_created_at
       OR (created_at = :cursor_created_at AND post_id < :cursor_post_id))
ORDER BY created_at DESC, post_id DESC
LIMIT :limit + 1
```

The cursor is a base64url JSON payload `{created_at, post_id}` plus an HMAC-SHA256
signature keyed by `CURSOR_SECRET` (falling back to `JWT_SECRET`). A tampered cursor
fails signature verification and returns `400 INVALID_CURSOR`; it never reaches SQL.

This makes pagination stable under inserts: a new post appears above the first page and
does not shift items between pages, and posts with identical timestamps are not skipped
or repeated because `post_id` is the tiebreaker.

## Read path

1. Load `FOLLOWING_PROJECTION` for the viewer. If absent/stale, refresh from
   social-graph (`/internal/follows/{id}/following-ids`) and persist.
2. Populate the candidate set:
   - **first page + cache hit**: Redis returns candidate IDs and the next cursor.
   - otherwise: ask post-service `/internal/posts/candidates` with the author set and
     cursor; on the first page, cache the result for 30 seconds.
3. Revalidate **every** candidate with post-service
   `/internal/posts/visibility/batch`. The check includes status, author account state
   and blocks. If the call fails, return `503` (fail closed).
4. Hydrate in parallel where possible:
   - post bodies: `/internal/posts/batch`
   - authors: `/internal/profiles/batch` (missing profiles become a placeholder)
   - interactions: `/internal/interactions/summaries`
5. Trim to `limit`, encode the cursor of the last returned item, respond.

## Cache contract

- **What is cached:** an ordered list of post IDs and the next cursor. Nothing user-
  generated, no counts, no bodies.
- **Key:** `brief:feed:v1:{viewer_id}:{limit}`.
- **TTL:** `FEED_CACHE_TTL_SECONDS`, default 30.
- **Invalidation:** follow/unfollow invalidates the follower; block invalidates both
  users; `POST_CREATED` invalidates the author's followers (capped); hide/restore and
  delete invalidate the author's followers.
- **Never trusted for authorization:** cached IDs still go through visibility
  revalidation, so a stale cache can only show fewer posts, never a forbidden one.
- **Redis failure:** logged at warning level, treated as a miss; the SQL path is used.
  Redis never participates in correctness.

## Degradation matrix

| Missing dependency | Result |
| --- | --- |
| Redis | SQL candidates; slower first page |
| interaction-service | summaries default to `0/0/false` |
| user-service | author display falls back to `user{ID}`, profile image `null` |
| social-graph (projection exists) | serve from the last projection |
| social-graph (no projection) | refresh fails; feed returns an empty page rather than guessing follows |
| post-service visibility | `503 SERVICE_UNAVAILABLE` |
| post-service batch hydration | `503`, because the feed cannot render unknown posts |

`cache_hit` is returned for observability and tests, not for client behaviour.

## Events that touch the feed

| Event | Action |
| --- | --- |
| `USER_FOLLOWED` | upsert projection row, invalidate follower's cache |
| `USER_UNFOLLOWED` | delete projection row, invalidate follower's cache |
| `USER_BLOCKED` | invalidate both users, remove follow rows both ways |
| `USER_UNBLOCKED` | invalidate both users |
| `POST_CREATED` | invalidate author + their followers' first pages |
| `POST_DELETED` | same, plus nothing to hydrate (post returns 404) |
| `POST_HIDDEN` / `POST_RESTORED` | invalidate author + followers |

Even if an invalidation is lost, correctness holds because the next request revalidates
visibility. The event only improves latency.
