# Durtle Emberglow

**Durtle Emberglow is an unofficial third-party companion for WaniKani.**

It is a self-hosted Docker service (the "emberglow") that keeps a local,
always-current cache of your WaniKani progress and exposes it to a Home
Assistant integration and to the Smouldering Durtles Android app. It is not
affiliated with, endorsed by, or made by WaniKani / Tofugu.

- Android client (unchanged): [Smouldering Durtles](https://github.com/jerryhcooke/smouldering_durtles)
- WaniKani: https://www.wanikani.com/
- Home Assistant integration: `ha/` in this repo (HACS custom integration `durtle_emberglow`)
- Distribution: GitHub Releases + Docker Hub (`newb23/durtle-emberglow`)

## What it does

| Component | Role |
| --- | --- |
| `durtle-emberglow` (Docker) | Polls the WaniKani v2 API, caches summary/assignments/subjects, exposes a small REST + SSE API on the LAN |
| Home Assistant custom integration | Talks to the container API; provides sensors, binary sensors, events and services |
| Smouldering Durtles | Stays exactly as-is; the container is a companion, not a replacement |

## Quick start

```bash
cp deploy/stack/.env.example deploy/stack/.env   # add your WANIKANI_TOKEN
docker compose -f deploy/stack/docker-compose.yml up -d
curl http://localhost:8787/healthz
```

See `docs/architecture.md` for the connectivity design and `docs/wanikani-api-notes.md`
for the API facts this project is built on.
