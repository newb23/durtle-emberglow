"""Background sync loop: polls WaniKani and writes snapshots to the store."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from .config import Settings
from .events import EventBus
from .store import Store
from .wanikani import WaniKaniClient, WaniKaniError, summarize_summary

log = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class Syncer:
    def __init__(
        self,
        settings: Settings,
        client: WaniKaniClient,
        store: Store,
        bus: EventBus,
    ):
        self.settings = settings
        self.client = client
        self.store = store
        self.bus = bus
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.last_error: str | None = None

    # --- lifecycle -----------------------------------------------------
    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="emberglow-sync")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        if not self.settings.wanikani_token:
            log.warning("DURTLE_WANIKANI_TOKEN is not set; sync loop disabled")
            return
        # Initial full sync immediately, then poll on the fastest cadence.
        # Order matters: the cheap, hot endpoints go first so the API/HA sees
        # something useful within seconds; the big subject backfill comes last.
        next_due: dict[str, datetime] = {}
        first_pass = True
        while not self._stop.is_set():
            now = _utcnow()
            for kind in self._order(first_pass):
                if kind in next_due and now < next_due[kind]:
                    continue
                try:
                    await getattr(self, f"_sync_{kind}")()
                    self.last_error = None
                except WaniKaniError as exc:
                    self.last_error = str(exc)
                    log.error("sync %s failed: %s", kind, exc)
                except Exception as exc:
                    self.last_error = repr(exc)
                    log.exception("sync %s crashed", kind)
                interval = getattr(self.settings, f"{kind}_interval")
                next_due[kind] = _utcnow() + timedelta(seconds=interval)
            first_pass = False
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=30)
            except TimeoutError:
                pass

    @staticmethod
    def _order(first_pass: bool) -> tuple[str, ...]:
        if first_pass:
            return ("user", "summary", "assignments", "subjects")
        return ("summary", "user", "assignments", "subjects")

    # --- individual syncs ---------------------------------------------
    async def _sync_summary(self) -> None:
        summary = await self.client.summary()
        snap = summarize_summary(summary)
        self.store.set_snapshot("summary", snap)
        self.bus.publish({"type": "summary", "data": snap})
        log.info(
            "summary: %s lessons, %s reviews due",
            snap["lessons_available"],
            snap["reviews_available"],
        )

    async def _sync_assignments(self) -> None:
        since = self.store.get_meta("assignments_last_sync")
        items = await self.client.assignments(updated_after=since)
        self.store.set_meta("assignments_last_sync", _iso(_utcnow()))
        if items:
            # Keep a compact rollup: counts by srs_stage + id->subject mapping.
            existing = self.store.get_snapshot("assignments") or {}
            for item in items:
                existing[str(item["id"])] = {
                    "subject_id": item["data"].get("subject_id"),
                    "subject_type": item["data"].get("subject_type"),
                    "srs_stage": item["data"].get("srs_stage"),
                    "available_at": item["data"].get("available_at"),
                    "passed_at": item["data"].get("passed_at"),
                    "burned_at": item["data"].get("burned_at"),
                }
            self.store.set_snapshot("assignments", existing)
            self.bus.publish({"type": "assignments", "updated": len(items)})
        log.info("assignments: %s updated (incremental)", len(items))

    async def _sync_subjects(self) -> None:
        since = self.store.get_meta("subjects_last_sync")
        items = await self.client.subjects(updated_after=since)
        self.store.set_meta("subjects_last_sync", _iso(_utcnow()))
        if items:
            existing = self.store.get_snapshot("subjects") or {}
            for item in items:
                d = item.get("data", {})
                existing[str(item["id"])] = {
                    "type": item.get("object"),
                    "level": d.get("level"),
                    "characters": d.get("characters"),
                    "slug": d.get("slug"),
                }
            self.store.set_snapshot("subjects", existing)
            self.bus.publish({"type": "subjects", "updated": len(items)})
        log.info("subjects: %s updated", len(items))

    async def _sync_user(self) -> None:
        user = await self.client.user()
        snap = {
            "username": user.get("username"),
            "level": user.get("level"),
            "profile_url": user.get("profile_url"),
            "started_at": user.get("started_at"),
            "vacation_started_at": user.get("current_vacation_started_at"),
            "subscription": {
                "active": (user.get("subscription") or {}).get("active"),
                "type": (user.get("subscription") or {}).get("type"),
                "max_level_granted": (user.get("subscription") or {}).get("max_level_granted"),
            },
        }
        self.store.set_snapshot("user", snap)
        self.bus.publish({"type": "user", "data": snap})
        log.info("user: level %s", snap["level"])
