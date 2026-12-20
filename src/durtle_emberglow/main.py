"""FastAPI app: REST + SSE surface for Home Assistant and companion clients."""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import StreamingResponse

from . import APP_NAME, __version__
from .config import Settings, get_settings
from .events import EventBus
from .store import Store
from .sync import Syncer
from .wanikani import WaniKaniClient

log = logging.getLogger(__name__)


def _make_api_key_guard(cfg: Settings):
    """Per-app API key dependency (tests build multiple apps with different keys)."""

    def _require_api_key(x_api_key: str | None = Header(default=None)) -> None:
        if cfg.api_key and x_api_key != cfg.api_key:
            raise HTTPException(status_code=401, detail="invalid or missing X-Api-Key")

    return _require_api_key


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    store = Store(cfg.db_path)
    bus = EventBus()
    client = WaniKaniClient(
        cfg.wanikani_token,
        base_url=cfg.wanikani_base_url,
        revision=cfg.wanikani_revision,
    )
    syncer = Syncer(cfg, client, store, bus)
    require_api_key = _make_api_key_guard(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        syncer.start()
        try:
            yield
        finally:
            await syncer.stop()
            await client.aclose()
            store.close()

    app = FastAPI(title=APP_NAME, version=__version__, lifespan=lifespan)
    app.state.settings = cfg
    app.state.store = store
    app.state.bus = bus
    app.state.syncer = syncer

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": APP_NAME,
            "version": __version__,
            "configured": bool(cfg.wanikani_token),
            "last_error": syncer.last_error,
        }

    @app.get("/api/v1/summary", dependencies=[Depends(require_api_key)])
    async def summary() -> dict[str, Any]:
        snap = store.get_snapshot("summary")
        if snap is None:
            raise HTTPException(status_code=503, detail="no summary yet; sync pending")
        return snap

    @app.get("/api/v1/user", dependencies=[Depends(require_api_key)])
    async def user() -> dict[str, Any]:
        snap = store.get_snapshot("user")
        if snap is None:
            raise HTTPException(status_code=503, detail="no user snapshot yet; sync pending")
        return snap

    @app.get("/api/v1/assignments", dependencies=[Depends(require_api_key)])
    async def assignments(
        srs_stage: Annotated[list[int] | None, Query(description="Filter by SRS stage")] = None,
    ) -> dict[str, Any]:
        snap = store.get_snapshot("assignments") or {}
        if srs_stage:
            wanted = set(srs_stage)
            snap = {k: v for k, v in snap.items() if v.get("srs_stage") in wanted}
        return {"count": len(snap), "assignments": snap}

    @app.get("/api/v1/subjects/{subject_id}", dependencies=[Depends(require_api_key)])
    async def subject(subject_id: str) -> dict[str, Any]:
        snap = store.get_snapshot("subjects") or {}
        found = snap.get(subject_id)
        if found is None:
            raise HTTPException(status_code=404, detail="unknown subject")
        return found

    @app.get("/api/v1/events", dependencies=[Depends(require_api_key)])
    async def events() -> StreamingResponse:
        queue = bus.subscribe()

        async def gen():
            try:
                # Prime the connection with a comment so proxies don't buffer it.
                yield ": connected to Durtle Emberglow\n\n"
                while True:
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=15.0)
                        yield f"data: {json.dumps(event)}\n\n"
                    except TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                bus.unsubscribe(queue)

        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


def run() -> None:
    import uvicorn

    cfg = get_settings()
    logging.basicConfig(level=getattr(logging, cfg.log_level.upper(), logging.INFO))
    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port, log_level=cfg.log_level.lower())


app = create_app()

if __name__ == "__main__":
    run()
