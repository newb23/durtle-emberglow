# Durtle Emberglow

**Unofficial third-party companion for WaniKani** — a self-hosted Docker service
that keeps a local cache of your WaniKani progress and exposes it over a small
REST + SSE API for Home Assistant and companion clients.

Not affiliated with, endorsed by, or made by WaniKani / Tofugu.

## What it does

- Polls the WaniKani v2 API (60 req/min limit respected; ~19 calls/hour by default)
- Caches summary, user, assignments and subjects in SQLite (`/data/emberglow.db`)
- Serves `/api/v1/summary`, `/api/v1/user`, `/api/v1/assignments`, `/api/v1/subjects/{id}`, `/api/v1/events` (SSE) and `/healthz`
- Companion to the [Smouldering Durtles](https://github.com/jerryhcooke/smouldering_durtles) Android app (which is unchanged and keeps talking to WaniKani directly)

## Quick start

```bash
docker run -d --name durtle-emberglow \
  -p 8787:8787 \
  -e DURTLE_WANIKANI_TOKEN=<your token> \
  -v emberglow-data:/data \
  newb23/durtle-emberglow:latest
```

or with the compose stack from the repository: `deploy/stack/docker-compose.yml`.

## Source & docs

- GitHub: https://github.com/newb23/durtle-emberglow
- Architecture & connectivity design: https://github.com/newb23/durtle-emberglow/blob/main/docs/connectivity-design.md
- Home Assistant integration: `ha/custom_components/durtle_emberglow` (HACS layout)

## Tags

`0.1.0`, `0.1`, `latest` — built for linux/amd64 and linux/arm64 on every `v*` tag.
