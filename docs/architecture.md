# Durtle Emberglow - architecture & connectivity design

Status: draft v0.1 (2026-12-20). Durtle Emberglow is an unofficial third-party
companion for WaniKani.

## Components

```
                     +---------------------------+
   WaniKani v2 API <---> durtle-emberglow container |  (single outbound HTTPS client)
   api.wanikani.com     |  - sync.py (poll loop)     |
                        |  - SQLite snapshot store   |
                        |  - FastAPI REST + SSE      |
                        +-----------+---------------+
                                    |  HTTP (LAN) /api/v1/*
                     +--------------+--------------+
                     |                             |
        Home Assistant integration         Smouldering Durtles (Android)
        (custom_components/                  (unchanged; future optional
         durtle_emberglow,                   companion endpoint usage)
         CoordinatorEntity polls 60s)
```

### Deliberate boundaries
- **The Android app is not modified.** It talks straight to WaniKani as today.
  The container is a companion: it caches what the app fetches (subjects,
  assignments, summary) and could later serve as a LAN mirror for the app.
- **The container is the only thing that holds the WaniKani token** (in `.env`,
  never baked into the image). Home Assistant authenticates to the container
  with `X-Api-Key` if `DURTLE_API_KEY` is set.
- **One writer to the WaniKani API.** The container polls; neither HA nor
  anything else hits WaniKani directly.

## WaniKani API facts the design depends on
Source: https://docs.api.wanikani.com/20170710/ (fetched 2026-12-20).

| Fact | Value |
| --- | --- |
| Auth | `Authorization: Bearer <token>` on every request; HTTPS only |
| Revision header | `Wanikani-Revision: 20170710` |
| Rate limit | 60 requests/minute; 429 with `RateLimit-Limit/Remaining/Reset` headers |
| Pagination | cursor-based, `pages.next_url` / `page_after_id`; 500 per page (1000 for reviews/subjects) |
| Incremental filter | `updated_after` (ISO 8601) on collection endpoints |
| Conditional requests | `If-None-Match` / `If-Modified-Since`; ETag + Last-Modified on responses |
| Summary cadence | summary report changes every hour; 25 hourly review buckets (now + 24h) |
| Subscription gating | `user.subscription.max_level_granted` (3 or 60); respect it for third-party tools |

Reference implementation behaviour (Smouldering Durtles, Apache-2.0):
- A client-side rate limiter of ~1.1 s between calls with back-off on 429.
- Sync tasks: `/v2/summary`, `/v2/user`, `/v2/subjects?updated_after=...`,
  `/v2/assignments?updated_after=...`, `/v2/review_statistics?updated_after=...`,
  `/v2/study_materials?updated_after=...`, `/v2/level_progressions?updated_after=...`,
  `/v2/spaced_repetition_systems`.
- Writes: `/v2/assignments/{id}/start`, `POST /v2/reviews`.

## Poll budget (defaults in config.py)

| Endpoint | Interval | Calls/hour |
| --- | --- | --- |
| summary | 300 s | 12 |
| assignments (incremental) | 600 s | 6 |
| user | 3600 s | 1 |
| subjects (incremental) | 86400 s | ~0 |
| **Total** | | **~19/h** vs 3600/h budget |

## REST surface exposed by the container

| Route | Returns |
| --- | --- |
| `GET /healthz` | liveness + configured flag + last sync error |
| `GET /api/v1/summary` | lessons_available, reviews_available, next_reviews_at, 24h upcoming buckets |
| `GET /api/v1/user` | username, level, subscription summary, vacation state |
| `GET /api/v1/assignments?srs_stage=...` | cached assignment rollup filtered by stage |
| `GET /api/v1/subjects/{id}` | cached subject (characters, level, slug, type) |
| `GET /api/v1/events` | SSE stream of summary/user/assignments snapshot updates |

All `/api/v1/*` routes require `X-Api-Key` when `DURTLE_API_KEY` is set.

## Home Assistant integration
- Polling coordinator (60 s) against the container; no direct WaniKani calls.
- Entities: `sensor.durtle_emberglow_reviews_available`, `lessons_available`,
  `next_reviews_at` (timestamp), `level`, `username`;
  `binary_sensor.durtle_emberglow_reviews_due`, `lessons_available`, `on_vacation`.
- Next step candidates: a `durtle_emberglow.refresh` service (force a sync),
  `calendar` entity from upcoming buckets, and HA automation blueprints
  ("notify me when reviews >= N and I'm home").

## Open questions for the research phase
1. Does WaniKani allow a LAN cache to serve a mobile client (subscription
   gating on the proxy side)? — see "Respecting Subscription Restrictions".
2. SSE vs WebSocket for HA: HA's `rest` integration can't consume SSE; a
   push-based path would need a custom integration listener (we have one).
3. Ship the HA integration as HACS custom repo, or as part of the same repo
   (already structured for HACS).
4. Docker Hub org: currently `newb23/durtle-emberglow` (personal). A
   `durtle-emberglow` org would need to be created by the account owner.
