import json
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import main, operations


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("HYDRA_LOG_FILE", str(tmp_path / "requests.log"))
    monkeypatch.setenv("HYDRA_LIMITS", "1")
    handlers = operations.configure()
    app = FastAPI()
    app.add_middleware(operations.Operations)

    @app.post("/routes")
    async def route():
        return {"ok": True}

    @app.get("/fail")
    async def fail():
        raise ValueError("secret-value")

    try:
        with TestClient(app) as session:
            yield session
    finally:
        for handler in handlers:
            operations.LOG.removeHandler(handler)
            handler.close()


def test_private_logs(client, tmp_path):
    headers = {"Authorization": "secret-token", "X-Request-ID": "secret-injected"}
    r = client.post("/routes?key=secret-query", headers=headers, json={"secret": "data"})
    assert r.status_code == 200
    assert UUID(r.headers["x-request-id"]).version == 4
    assert r.headers["cache-control"] == "no-store"
    other = client.get("/secret-path")
    assert r.headers["x-request-id"] != other.headers["x-request-id"]
    text = (tmp_path / "requests.log").read_text()
    assert "secret" not in text
    line = json.loads(text.splitlines()[0])
    assert line["request_id"] == r.headers["x-request-id"]
    assert line["duration_ms"] >= 0 and line["route"] == "/routes"


def test_headers(client):
    r = client.get("/unknown")
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_error(client, tmp_path):
    r = client.get("/fail")
    assert r.status_code == 500 and "secret" not in r.text
    text = (tmp_path / "requests.log").read_text()
    assert "secret" not in text and "ValueError" in text


def test_reject_body(client):
    assert client.post("/routes", content=b"a" * 16384).status_code == 200
    r = client.post("/routes", content=iter([b"a" * 16384, b"b"]))
    assert r.status_code == 413 and r.headers["x-request-id"]


def test_limit(client):
    for _ in range(5):
        client.post("/hazards", headers={"X-Forwarded-For": "192.0.2.1"})
    r = client.post("/hazards", headers={"X-Forwarded-For": "192.0.2.2"})
    assert r.status_code == 429 and 1 <= int(r.headers["retry-after"]) <= 60
    assert client.post("/routes").status_code == 200


def test_window(monkeypatch):
    monkeypatch.setattr(operations, "MAX_KEYS", 1)
    window = operations.Window()
    assert window.retry("a", 1, 0) == 0
    assert window.retry("a", 1, 59) == 1
    assert window.retry("b", 1, 59) > 0
    assert window.retry("b", 1, 60) == 0


def test_readonly(monkeypatch):
    monkeypatch.setenv("HYDRA_REPORT_WRITES", "0")
    response = TestClient(main.app).post("/hazards", json=dict(latitude=17.45, longitude=78.39, severity=0.5))
    assert response.status_code == 403


def test_rollover(client, tmp_path):
    handler = next(h for h in operations.LOG.handlers if isinstance(h, operations.RotatingFileHandler))
    handler.maxBytes = 300
    for _ in range(8):
        client.get("/health")
    assert (tmp_path / "requests.log.1").exists()
    assert not (tmp_path / "requests.log.4").exists()
