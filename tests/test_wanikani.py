"""Tests for the WaniKani client against mocked HTTP responses."""
from __future__ import annotations

import httpx
import pytest

from durtle_emberglow.wanikani import RateLimiter, WaniKaniClient, WaniKaniError, summarize_summary


def _mock_transport(handler):
    return httpx.MockTransport(handler)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def fast_limiter():
    return RateLimiter(interval=0.0)


async def test_client_sends_auth_and_revision_headers(fast_limiter):
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update({k.lower(): v for k, v in request.headers.items()})
        return httpx.Response(200, json={"data": {"username": "kyle", "level": 5}})

    client = WaniKaniClient(
        "test-token", limiter=fast_limiter, transport=_mock_transport(handler)
    )
    user = await client.user()
    await client.aclose()

    assert user["username"] == "kyle"
    assert seen["authorization"] == "Bearer test-token"
    assert seen["wanikani-revision"] == "20170710"


async def test_collection_follows_pages_next_url(fast_limiter):
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "page_after_id" not in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": [{"id": 1}],
                    "pages": {"next_url": "https://api.wanikani.com/v2/assignments?page_after_id=1"},
                },
            )
        return httpx.Response(200, json={"data": [{"id": 2}], "pages": {"next_url": None}})

    client = WaniKaniClient("t", limiter=fast_limiter, transport=_mock_transport(handler))
    items = await client.assignments()
    await client.aclose()

    assert [i["id"] for i in items] == [1, 2]
    assert len(calls) == 2


async def test_429_backs_off_then_retries(fast_limiter):
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"RateLimit-Reset": "0"}, json={"error": "Rate Limit Exceeded"})
        return httpx.Response(200, json={"data": {"username": "kyle"}})

    client = WaniKaniClient("t", limiter=fast_limiter, transport=_mock_transport(handler))
    user = await client.user()
    await client.aclose()

    assert attempts["n"] == 2
    assert user["username"] == "kyle"


async def test_error_raises_wanikani_error(fast_limiter):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "Unauthorized. Nice try."})

    client = WaniKaniClient("t", limiter=fast_limiter, transport=_mock_transport(handler))
    with pytest.raises(WaniKaniError) as exc:
        await client.user()
    await client.aclose()
    assert exc.value.status == 401


def test_summarize_summary_counts_buckets():
    summary = {
        "lessons": [{"available_at": "2026-12-20T00:00:00Z", "subject_ids": [1, 2, 3]}],
        "next_reviews_at": "2026-12-20T01:00:00Z",
        "reviews": [
            {"available_at": "2026-12-20T00:00:00Z", "subject_ids": [10, 11]},
            {"available_at": "2026-12-20T01:00:00Z", "subject_ids": [12]},
            {"available_at": "2026-12-20T02:00:00Z", "subject_ids": []},
        ],
    }
    out = summarize_summary(summary)
    assert out["lessons_available"] == 3
    assert out["reviews_available"] == 2
    assert out["next_reviews_at"] == "2026-12-20T01:00:00Z"
    assert out["upcoming_reviews"] == [
        {"available_at": "2026-12-20T01:00:00Z", "count": 1},
        {"available_at": "2026-12-20T02:00:00Z", "count": 0},
    ]
