"""End-to-end sync test: fake WaniKani via httpx.MockTransport -> store -> API."""
from __future__ import annotations

import httpx
import pytest

from durtle_emberglow.config import Settings
from durtle_emberglow.events import EventBus
from durtle_emberglow.store import Store
from durtle_emberglow.sync import Syncer
from durtle_emberglow.wanikani import RateLimiter, WaniKaniClient, WaniKaniError


def _fake_wanikani(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/v2/summary":
        return httpx.Response(200, json={
            "data": {
                "lessons": [{"available_at": "2026-12-20T00:00:00Z", "subject_ids": [1, 2]}],
                "next_reviews_at": "2026-12-20T01:00:00Z",
                "reviews": [
                    {"available_at": "2026-12-20T00:00:00Z", "subject_ids": [10, 11, 12]},
                    {"available_at": "2026-12-20T01:00:00Z", "subject_ids": [13]},
                ],
            }
        })
    if path == "/v2/user":
        return httpx.Response(200, json={"data": {
            "username": "kyle", "level": 12, "profile_url": "https://www.wanikani.com/users/kyle",
            "started_at": "2020-01-01T00:00:00Z", "current_vacation_started_at": None,
            "subscription": {"active": True, "type": "lifetime", "max_level_granted": 60},
        }})
    if path == "/v2/assignments":
        return httpx.Response(200, json={"data": [
            {"id": 100, "object": "assignment", "data": {
                "subject_id": 10, "subject_type": "kanji", "srs_stage": 3,
                "available_at": "2026-12-20T00:00:00Z", "passed_at": None, "burned_at": None}},
        ], "pages": {"next_url": None}})
    if path == "/v2/subjects":
        return httpx.Response(200, json={"data": [
            {"id": 10, "object": "kanji", "data": {"level": 1, "characters": "火", "slug": "fire"}},
        ], "pages": {"next_url": None}})
    return httpx.Response(404, json={"error": "not found"})


async def test_syncer_populates_store_and_bus(tmp_path):
    settings = Settings(wanikani_token="t", db_path=str(tmp_path / "t.db"))
    store = Store(settings.db_path)
    bus = EventBus()
    queue = bus.subscribe()
    client = WaniKaniClient(
        "t", limiter=RateLimiter(0.0), transport=httpx.MockTransport(_fake_wanikani)
    )
    syncer = Syncer(settings, client, store, bus)

    await syncer._sync_summary()
    await syncer._sync_user()
    await syncer._sync_assignments()
    await syncer._sync_subjects()
    await client.aclose()

    assert store.get_snapshot("summary")["reviews_available"] == 3
    assert store.get_snapshot("summary")["lessons_available"] == 2
    assert store.get_snapshot("user")["level"] == 12
    assert store.get_snapshot("assignments")["100"]["srs_stage"] == 3
    assert store.get_snapshot("subjects")["10"]["characters"] == "火"
    # bus got one event per sync
    events = []
    while not queue.empty():
        events.append(queue.get_nowait())
    assert {e["type"] for e in events} == {"summary", "user", "assignments", "subjects"}
    store.close()


async def test_syncer_records_error_on_failure(tmp_path):
    settings = Settings(wanikani_token="t", db_path=str(tmp_path / "t.db"))
    store = Store(settings.db_path)
    bus = EventBus()
    client = WaniKaniClient(
        "t", limiter=RateLimiter(0.0),
        transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "Unauthorized. Nice try."})),
    )
    syncer = Syncer(settings, client, store, bus)
    with pytest.raises(WaniKaniError):
        await syncer._sync_summary()
    await client.aclose()
    store.close()
