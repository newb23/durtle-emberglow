"""Thin async WaniKani v2 API client.

Facts this module relies on (from https://docs.api.wanikani.com/20170710/):
  * Auth: ``Authorization: Bearer <token>`` header on every request.
  * Revision header: ``Wanikani-Revision: 20170710``.
  * Rate limit: 60 requests/minute; 429 responses include RateLimit-* headers.
  * Collections paginate with ``pages.next_url``; ``updated_after`` is an
    incremental filter accepted by collection endpoints.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from . import USER_AGENT

log = logging.getLogger(__name__)

# WaniKani emits 25 hourly "reviews" buckets: now + 24h.
SUMMARY_REVIEW_BUCKETS = 25


class WaniKaniError(RuntimeError):
    def __init__(self, status: int, message: str = ""):
        super().__init__(f"WaniKani API error {status}: {message}")
        self.status = status
        self.message = message


class RateLimiter:
    """Serialises outbound calls to at most one every ``interval`` seconds."""

    def __init__(self, interval: float = 1.1):
        self.interval = interval
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def wait(self) -> None:
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            delay = self.interval - (now - self._last)
            if delay > 0:
                await asyncio.sleep(delay)
            self._last = loop.time()


class WaniKaniClient:
    def __init__(
        self,
        token: str,
        *,
        base_url: str = "https://api.wanikani.com/v2",
        revision: str = "20170710",
        limiter: RateLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.revision = revision
        self.limiter = limiter or RateLimiter()
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Wanikani-Revision": revision,
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
            timeout=httpx.Timeout(30.0, connect=10.0),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        await self.limiter.wait()
        full_url = url if url.startswith("http") else f"{self.base_url}/{url.lstrip('/')}"
        resp = await self._client.get(full_url, params=params)
        if resp.status_code == 429:
            # Back off using the server's RateLimit-Reset if present.
            reset = resp.headers.get("RateLimit-Reset")
            wait = 5.0
            if reset and reset.isdigit():
                wait = max(1.0, min(60.0, float(reset) - datetime.now(UTC).timestamp()))
            log.warning("Rate limited by WaniKani, sleeping %.1fs", wait)
            await asyncio.sleep(wait)
            await self.limiter.wait()
            resp = await self._client.get(full_url, params=params)
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except Exception:  # noqa: BLE001
                body = {"error": resp.text[:200]}
            raise WaniKaniError(resp.status_code, str(body.get("error") or body))
        return resp.json()

    async def user(self) -> dict[str, Any]:
        return (await self._get("user"))["data"]

    async def summary(self) -> dict[str, Any]:
        return (await self._get("summary"))["data"]

    async def subjects(self, *, updated_after: str | None = None) -> list[dict[str, Any]]:
        params = {"updated_after": updated_after} if updated_after else None
        return await self._collect("subjects", params)

    async def assignments(self, *, updated_after: str | None = None) -> list[dict[str, Any]]:
        params = {"updated_after": updated_after} if updated_after else None
        return await self._collect("assignments", params)

    async def review_statistics(self, *, updated_after: str | None = None) -> list[dict[str, Any]]:
        params = {"updated_after": updated_after} if updated_after else None
        return await self._collect("review_statistics", params)

    async def study_materials(self, *, updated_after: str | None = None) -> list[dict[str, Any]]:
        params = {"updated_after": updated_after} if updated_after else None
        return await self._collect("study_materials", params)

    async def _collect(self, path: str, params: dict[str, Any] | None) -> list[dict[str, Any]]:
        """Walk a paginated collection via pages.next_url."""
        out: list[dict[str, Any]] = []
        page = await self._get(path, params)
        while True:
            out.extend(page.get("data", []))
            next_url = (page.get("pages") or {}).get("next_url")
            if not next_url:
                return out
            page = await self._get(next_url)


def summarize_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """Reduce a /summary payload to the fields Home Assistant cares about.

    Summary schema: lessons[] (available_at, subject_ids) and reviews[]
    (25 hourly buckets, each with available_at + subject_ids).
    """
    lesson_ids: list[int] = []
    for bucket in summary.get("lessons", []):
        lesson_ids.extend(bucket.get("subject_ids", []))

    review_buckets = summary.get("reviews", [])
    due_now: list[int] = []
    upcoming: list[dict[str, Any]] = []
    if review_buckets:
        # The first bucket is "now"; later buckets are the next 24 hours.
        due_now = list(review_buckets[0].get("subject_ids", []))
        for bucket in review_buckets[1:]:
            ids = bucket.get("subject_ids", [])
            upcoming.append({"available_at": bucket.get("available_at"), "count": len(ids)})

    return {
        "lessons_available": len(lesson_ids),
        "reviews_available": len(due_now),
        "next_reviews_at": summary.get("next_reviews_at"),
        "upcoming_reviews": upcoming,
        "fetched_at": datetime.now(UTC).isoformat(),
    }
