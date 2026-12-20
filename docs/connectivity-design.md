# Connectivity design - Durtle Emberglow v0.1

Status: working draft, 2026-12-20. Verified live against WaniKani v2 on the
same date (account `omninewb`, level 4, lifetime subscription).

## 1. Topology

```
 WaniKani v2 API (api.wanikani.com, HTTPS only)
        ^  |
        |  |  GET /user /summary /subjects /assignments ...   (Bearer token + Wanikani-Revision: 20170710)
        |  v
 +------------------------------------------------------------+
 |  durtle-emberglow  (Docker, single process, LAN host:8787) |  <- only holder of the WaniKani token
 |    sync.py    poll loop: user/summary (fast), assignments   |
 |               (incremental, updated_after), subjects (daily)|
 |    store.py   SQLite snapshots  (/data/emberglow.db)       |
 |    main.py    FastAPI: /api/v1/{summary,user,assignments,  |
 |               subjects/{id},events} + /healthz              |
 +----------------------+-------------------------------------+
        |  HTTP (LAN)   ^  HTTP /api/v1/* (X-Api-Key optional)
        |               |
        |      +--------+-------------------+
        |      |  Home Assistant            |  custom_components/durtle_emberglow
        |      |  EmberglowCoordinator      |  polls container every 60s (no direct WaniKani calls)
        |      |  sensors + binary sensors  |
        |      +----------------------------+
        |
   Smouldering Durtles (Android) --- unchanged, talks to WaniKani directly.
                                     Future: optional companion endpoint.
```

## 2. Verified facts (live, 2026-12-20)

| Check | Result |
| --- | --- |
| `GET /v2/user` with token | 200, `omninewb`, level 4, subscription lifetime / max_level_granted 60 |
| `GET /v2/summary` | 200, 27 lessons, 159 reviews due, 25 hourly buckets, `next_reviews_at` "now" hour |
| `GET /v2/assignments` | 692 assignments; stages {0:259, 4:54, 5:20, 6:85, 7:274} |
| `GET /v2/subjects` | 9,474 subjects over 10 pages (subjects page size 1000, cursor via `page_after_id`) |
| Rate headers | `ratelimit-limit/remaining/reset` present on every response |
| First-pass ordering | after change: `user` and `summary` ready in <5 s; subjects backfill ~30 s |

## 3. Poll budget (defaults)

| Endpoint | Interval | Calls/hour |
| --- | --- | --- |
| summary | 300 s | 12 |
| user | 3600 s | 1 |
| assignments (`updated_after`) | 600 s | 6 |
| subjects (`updated_after`) | 86400 s | ~0 |
| **Total** | | **~19** vs 3600/h budget (60 req/min) |

Client-side limiter: 1.1 s floor between calls, burst 1, 429 back-off using
`RateLimit-Reset` (same convention as Smouldering Durtles' RateLimiter.java).

## 4. Container API (contract for HA + future clients)

- `GET /healthz` -> `{status, app, version, configured, last_error}` (no auth)
- `GET /api/v1/summary` -> `{lessons_available, reviews_available, next_reviews_at, upcoming_reviews[24], fetched_at}`
- `GET /api/v1/user` -> `{username, level, profile_url, started_at, vacation_started_at, subscription{active,type,max_level_granted}}`
- `GET /api/v1/assignments?srs_stage=1&srs_stage=8` -> `{count, assignments{id: {subject_id, subject_type, srs_stage, available_at, passed_at, burned_at}}}`
- `GET /api/v1/subjects/{id}` -> `{type, level, characters, slug}`
- `GET /api/v1/events` -> `text/event-stream` of `{type: summary|user|assignments|subjects, ...}` (15 s keepalive)
- Auth: when `DURTLE_API_KEY` is set, all `/api/v1/*` require `X-Api-Key`.

## 5. Home Assistant integration

- `custom_components/durtle_emberglow` (HACS layout, domain `durtle_emberglow`)
- Config flow: host, port (8787), optional API key; probes `/healthz` and checks
  the `app` field equals "Durtle Emberglow".
- Coordinator: 60 s, fans out two container calls (`summary`, `user`); raises
  `ConfigEntryNotReady` / `UpdateFailed` on failure.
- Entities: `sensor.*_reviews_available`, `*_lessons_available`, `*_next_reviews_at`
  (device_class timestamp), `*_level`, `*_username`;
  `binary_sensor.*_reviews_due`, `*_lessons_available`, `*_on_vacation`.

## 6. Distribution

- GitHub: `newb23/durtle-emberglow` (public, main). CI on push; Release on `v*` tag.
- Container: `ghcr.io/newb23/durtle-emberglow` (always pushed) and
  `<DOCKERHUB_USERNAME>/durtle-emberglow` (pushed when the `Global` environment
  provides `secrets.DOCKERHUB_TOKEN` + `vars.DOCKERHUB_USERNAME`; same pattern
  as ChoreTracker's `docker-publish.yml`).
- Compose stack: `deploy/stack/docker-compose.yml` with `.env` (token, api key, port, tag).

## 7. Decisions / assumptions to confirm

1. Token scopes: the supplied key is read-only (user/summary/subjects work;
   no write scopes were used). The service never writes to WaniKani in v0.1.
2. The container does not proxy WaniKani for the Android app in v0.1; that
   stays out until the subscription-gating rule for caches is reviewed.
3. `updated_after` is treated as the collection's incremental cursor;
   assignments/subjects state is merged into the snapshot by id.
4. Subject backfill on first start is ~10 pages / ~12 s at 1.1 s per call.
5. SSE is available for push-style consumers; the stock HA `rest` integration
   cannot consume it, so the custom integration polls.
6. WaniKani rate limiting is per token+IP; only the container calls WaniKani
   from the LAN, so the app's and container's budgets don't collide.

## 8. Next steps

- [ ] Add `DOCKERHUB_TOKEN` to the `Global` environment on the new repo (or move
      both repos' publishing into one shared setup) to turn on Docker Hub pushes.
- [ ] Wire HA to the running container: base URL, port 8787, optional API key.
- [ ] HA `calendar` entity from `upcoming_reviews` + `durtle_emberglow.refresh` service.
- [ ] Decide on write features (reviews:create, assignments:start) - needs a
      write-scoped token, so it stays opt-in.
