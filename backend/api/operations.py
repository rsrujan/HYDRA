"""Single-worker request controls and structured telemetry for the HYDRA demo."""
import json
import logging
import os
import sys
from collections import deque
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from math import ceil
from pathlib import Path
from time import monotonic
from uuid import uuid4

from starlette.responses import JSONResponse

LOG = logging.getLogger("hydra.requests")
MAX_BODY = 16384
MAX_KEYS = 4096


def configure():
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    handlers = [logging.StreamHandler(sys.stderr)]
    if path := os.getenv("HYDRA_LOG_FILE"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(path, maxBytes=5 * 1024**2,
                                            backupCount=3, encoding="utf-8"))
    for handler in handlers:
        LOG.addHandler(handler)
    return handlers


def writes_enabled():
    return os.getenv("HYDRA_REPORT_WRITES", "1") == "1"


def log_error(event, exc):
    LOG.error(json.dumps(dict(event=event, error_type=type(exc).__name__)))


class Window:
    """Called on the server event loop without yielding between check and update."""
    def __init__(self):
        self.entries = {}

    def retry(self, key, limit, now):
        if key not in self.entries and len(self.entries) >= MAX_KEYS:
            self.entries = {k: q for k, q in self.entries.items() if q[-1] > now - 60}
            if len(self.entries) >= MAX_KEYS:
                return 60
        q = self.entries.setdefault(key, deque())
        while q and q[0] <= now - 60:
            q.popleft()
        if len(q) >= limit:
            return max(1, ceil(q[0] + 60 - now))
        q.append(now)
        return 0


class Operations:
    def __init__(self, app):
        self.app = app
        self.window = Window()
        self.limited = os.getenv("HYDRA_LIMITS", "0") == "1"

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = monotonic()
        rid = uuid4().hex
        method = scope["method"]
        status = 500
        started = False
        failure = None

        async def respond(message):
            nonlocal status, started
            if message["type"] == "http.response.start":
                started = True
                status = message["status"]
                message["headers"] = list(message.get("headers", [])) + [
                    (b"x-request-id", rid.encode()), (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"), (b"referrer-policy", b"no-referrer")]
                if method == "POST" or scope["path"] in ("/health", "/hazards"):
                    message["headers"].append((b"cache-control", b"no-store"))
            await send(message)

        async def reject(code, detail, headers=None):
            await JSONResponse({"detail": detail}, status_code=code, headers=headers)(scope, receive, respond)

        try:
            if self.limited and scope["path"] != "/health":
                group = "reports" if method == "POST" and scope["path"].rstrip("/") == "/hazards" else (
                    "post" if method == "POST" else "read")
                client = (scope.get("client") or ("unknown",))[0]
                delay = self.window.retry((client, group), {"reports": 5, "post": 60, "read": 240}[group], start)
                if delay:
                    return await reject(429, "Request limit reached. Retry later.", {"Retry-After": str(delay)})
            if method == "POST":
                body = bytearray()
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        status = 499
                        return
                    chunk = event.get("body", b"")
                    if len(body) + len(chunk) > MAX_BODY:
                        return await reject(413, "Request body too large.")
                    body.extend(chunk)
                    if not event.get("more_body"):
                        break
                pending = True

                async def replay():
                    nonlocal pending
                    if pending:
                        pending = False
                        return {"type": "http.request", "body": bytes(body), "more_body": False}
                    return await receive()

                await self.app(scope, replay, respond)
            else:
                await self.app(scope, receive, respond)
        except Exception as exc:
            failure = type(exc).__name__
            if started:
                raise
            await reject(500, "Internal server error.")
        finally:
            route = getattr(scope.get("route"), "path", None) or "static-or-unmatched"
            LOG.info(json.dumps(dict(event="request", time=datetime.now(timezone.utc).isoformat(),
                                     request_id=rid, method=method if method in ("GET", "POST", "HEAD", "OPTIONS") else "OTHER",
                                     route=route, status=status, error_type=failure,
                                     duration_ms=round((monotonic() - start) * 1000, 3))))
