"""Tests for the FastAPI surface using httpx ASGITransport."""
from __future__ import annotations

import httpx
import pytest

from durtle_emberglow.config import Settings
from durtle_emberglow.events import EventBus
from durtle_emberglow.main import create_app
from durtle_emberglow.store import Store


@pytest.fixture
def settings(tmp_path):
    return Settings(
        wanikani_token="",
        api_key="",
        db_path=str(tmp_path / "t.db"),
        summary_interval=3600,
        assignments_interval=3600,
        subjects_interval=3600,
        user_interval=3600,
    )


def _seed(db_path: str) -> None:
    store = Store(db_path)
    store.set_snapshot("summary", {"lessons_available": 4, "reviews_available": 7, "next_reviews_at": "2026-12-20T10:00:00Z"})
    store.set_snapshot("user", {"username": "kyle", "level": 12})
    store.set_snapshot("assignments", {"1": {"srs_stage": 3, "subject_id": 5}, "2": {"srs_stage": 8, "subject_id": 6}})
    store.set_snapshot("subjects", {"5": {"characters": "火", "level": 1, "slug": "fire", "type": "kanji"}})
    store.close()


async def test_healthz(settings):
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # lifespan is not run by ASGITransport by default; call the route directly
        resp = await client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["app"] == "Durtle Emberglow"
    assert body["configured"] is False


async def test_summary_returns_503_until_synced(settings):
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/summary")
    assert resp.status_code == 503


async def test_summary_and_assignments_from_store(settings):
    _seed(settings.db_path)
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        summary = await client.get("/api/v1/summary")
        assignments = await client.get("/api/v1/assignments", params={"srs_stage": 8})
        subject = await client.get("/api/v1/subjects/5")
        missing = await client.get("/api/v1/subjects/999")
        user = await client.get("/api/v1/user")
    assert summary.status_code == 200
    assert summary.json()["reviews_available"] == 7
    assert assignments.json()["count"] == 1
    assert subject.json()["characters"] == "火"
    assert missing.status_code == 404
    assert user.json()["level"] == 12


async def test_api_key_enforced_when_set(tmp_path):
    cfg = Settings(wanikani_token="", api_key="secret", db_path=str(tmp_path / "t.db"))
    _seed(cfg.db_path)
    app = create_app(cfg)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        denied = await client.get("/api/v1/summary")
        allowed = await client.get("/api/v1/summary", headers={"X-Api-Key": "secret"})
    assert denied.status_code == 401
    assert allowed.status_code == 200


def test_event_bus_drops_oldest_when_full():
    bus = EventBus()
    q = bus.subscribe()
    for i in range(40):
        bus.publish({"i": i})
    assert q.qsize() == 32
    assert q.get_nowait()["i"] == 8
    bus.unsubscribe(q)
