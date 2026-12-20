"""SQLite-backed cache and state store."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


class Store:
    """Thread-safe SQLite store. One connection, guarded by a lock (uvicorn runs
    the sync store calls in the single worker loop; the lock keeps it safe for
    the scheduler's asyncio.to_thread hops too)."""

    def __init__(self, path: str = "/data/emberglow.db"):
        self.path = Path(path)
        if self.path.parent and not self.path.parent.exists():
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            except PermissionError:
                # e.g. default /data path when running outside the container
                raise PermissionError(
                    f"cannot create database directory {self.path.parent}; "
                    "set DURTLE_DB_PATH to a writable location"
                ) from None
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- snapshots -----------------------------------------------------
    def set_snapshot(self, key: str, value: Any) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO snapshot (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, json.dumps(value), _now()),
            )
            self._conn.commit()

    def get_snapshot(self, key: str) -> Any | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM snapshot WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else None

    def snapshot_updated_at(self, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT updated_at FROM snapshot WHERE key=?", (key,)
            ).fetchone()
        return row["updated_at"] if row else None

    # --- meta ----------------------------------------------------------
    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            self._conn.commit()

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
