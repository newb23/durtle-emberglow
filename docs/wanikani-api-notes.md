# WaniKani API v2 - working notes (fetched 2026-12-20)

Source: https://docs.api.wanikani.com/20170710/ ("WaniKani API v2 Revision 20170710").
These are the facts the Durtle Emberglow design depends on; the doc says it may
change, so re-check before relying on a detail.

## Essentials
- Base URL: `https://api.wanikani.com/v2`
- Auth header on every request: `Authorization: Bearer <personal access token>`
  (token managed at wanikani.com Settings -> API Tokens). HTTPS only.
- Revision header: `Wanikani-Revision: 20170710` (defaults to first revision if absent).
  Breaking changes bump the revision date; non-breaking additions don't.
- Rate limit: 60 requests/minute. On 429 the body says "Rate Limit Exceeded" and the
  response carries `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` (epoch s).
- Errors: 401 "Unauthorized. Nice try.", 403, 404, 409, 422 (with message), 500, 503.

## Collections & caching
- Collections return `{object, url, pages{next_url, previous_url, per_page}, total_count, data_updated_at, data[]}`.
- Default page size 500; reviews and subjects 1000. Cursor pagination via
  `page_after_id` / `page_before_id` or simply follow `pages.next_url`.
- `updated_after` (ISO 8601) filters collections to records changed since a timestamp.
- `If-None-Match` / `If-Modified-Since` supported on every endpoint (ETag/Last-Modified);
  304 with empty body when unchanged. If both given, If-None-Match wins.
- Arrays in query params are comma-delimited: `?subject_ids=8,16,64`.

## Endpoints used / planned
| Endpoint | Notes |
| --- | --- |
| `GET /user` | level, username, subscription{active,type,max_level_granted,period_ends_at}, preferences, vacation_started_at |
| `GET /summary` | lessons[] + reviews[] (25 hourly buckets: now + next 24h), next_reviews_at; changes hourly |
| `GET /subjects` | supported by `updated_after`; paginated 1000/page |
| `GET /assignments` | filters: `immediately_available_for_lessons`, `immediately_available_for_review`, `in_review`, `levels`, `srs_stages`, `started`, `subject_ids`, `updated_after`, `hidden`, `burned`, ... |
| `GET /review_statistics` | `updated_after` supported |
| `GET /study_materials` | create/update supported (POST/PUT) |
| `GET /level_progressions` | `updated_after` supported |
| `GET /spaced_repetition_systems` | SRS stage definitions |
| `POST /assignments/{id}/start` | start a lesson |
| `POST /reviews` | submit a review session item: `{review:{assignment_id|subject_id, incorrect_meaning_answers, incorrect_reading_answers, created_at?}}`; unpersisted response has id 0 |

## Subscription gating (important for third-party tools)
- `user.subscription.max_level_granted` is 3 (free) or 60 (paid).
- Third-party apps must not serve subjects above max_level_granted, must not
  submit lessons/reviews for them, and must be non-commercial.
- `type` is free | recurring | lifetime | unknown; `period_ends_at` null for free/lifetime.

## Branding rules (per the API docs)
- Product name must not include "WaniKani"; use "unofficial" next to any WaniKani
  subtitle; state "unofficial third-party app" at the top of descriptions.
- Don't copy WaniKani artwork/UI/mascots.

## Observed behaviour in Smouldering Durtles (reference implementation)
- Client-side rate limiter: 1.1 s between calls, burst 1, pause on 429 (`RateLimiter.java`).
- Sync tasks call: /v2/summary, /v2/user, /v2/subjects?updated_after, /v2/assignments?updated_after,
  /v2/review_statistics?updated_after, /v2/study_materials?updated_after,
  /v2/level_progressions?updated_after, /v2/spaced_repetition_systems.
- Sends `User-Agent: <app name>/<version>` and `Wanikani-Revision: 20170710`.
- `updated_after` timestamps are formatted as ISO offset date-time in UTC.
- Changelog notes a workaround around a WaniKani "API bug" via per-subject resync
  (2024-12-21, v1.1.2) — worth checking whether that still applies.
- Resurrection uses a web-login based undocumented interface (not the v2 API).
