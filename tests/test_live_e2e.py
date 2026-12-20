"""Live end-to-end: fake WaniKani server on localhost -> Sync loop -> HTTP API."""
from __future__ import annotations

import asyncio
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

import httpx

from durtle_emberglow.config import Settings
from durtle_emberglow.main import create_app


def _fake_handler(payloads: dict[str, dict]):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlparse(self.path).path
            body = payloads.get(path, {"error": "not found"})
            data = json.dumps(body).encode()
            self.send_response(200 if path in payloads else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return Handler


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


async def _wait_for(client: httpx.AsyncClient, path: str, tries: int = 80):
    r = None
    for _ in range(tries):
        r = await client.get(path)
        if r.status_code == 200:
            return r
        await asyncio.sleep(0.1)
    return r


async def test_full_loop_with_fake_wanikani(tmp_path):
    port = _free_port()
    payloads = {
        "/v2/summary": {"data": {
            "lessons": [{"available_at": "2026-12-20T00:00:00Z", "subject_ids": [1]}],
            "next_reviews_at": "2026-12-20T05:00:00Z",
            "reviews": [
                {"available_at": "2026-12-20T00:00:00Z", "subject_ids": [10, 11]},
                {"available_at": "2026-12-20T01:00:00Z", "subject_ids": [12]},
            ],
        }},
        "/v2/user": {"data": {
            "username": "kyle", "level": 12, "profile_url": None, "started_at": None,
            "current_vacation_started_at": None,
            "subscription": {"active": True, "type": "lifetime", "max_level_granted": 60},
        }},
        "/v2/assignments": {"data": [], "pages": {"next_url": None}},
        "/v2/subjects": {"data": [], "pages": {"next_url": None}},
    }
    server = HTTPServer(("127.0.0.1", port), _fake_handler(payloads))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        cfg = Settings(
            wanikani_token="t",
            wanikani_base_url=f"http://127.0.0.1:{port}/v2",
            db_path=str(tmp_path / "live.db"),
            min_request_interval=0.0,
            summary_interval=3600,
            assignments_interval=3600,
            subjects_interval=3600,
            user_interval=3600,
        )
        app = create_app(cfg)
        transport = httpx.ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            r = await _wait_for(client, "/api/v1/summary")
            assert r is not None and r.status_code == 200, "sync loop did not populate the summary"
            assert r.json()["reviews_available"] == 2
            assert r.json()["lessons_available"] == 1

            u = await _wait_for(client, "/api/v1/user")
            assert u is not None and u.status_code == 200
            assert u.json()["username"] == "kyle"
            assert u.json()["subscription"]["max_level_granted"] == 60

            h = await client.get("/healthz")
            assert h.json()["configured"] is True
    finally:
        server.shutdown()
        server.server_close()
