from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone

import networkx as nx
import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.engine import hazard_manager as store
from backend.engine.flood_risk_engine import (
    DESTINATION,
    START,
    drivable,
    restricted_ways,
)

trip = dict(
    start_latitude=START[0],
    start_longitude=START[1],
    destination_latitude=DESTINATION[0],
    destination_longitude=DESTINATION[1],
)
report = dict(
    latitude=17.4496259,
    longitude=78.3958652,
    radius=110,
    severity=0.95,
    expiry_hours=24,
)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as m:
        m.setenv("HYDRA_DB", str(tmp_path_factory.mktemp("db") / "test.sqlite3"))
        with TestClient(app) as c:
            yield c


@pytest.fixture(autouse=True)
def clean(client):
    with closing(store.connect()) as db, db:
        db.execute("DELETE FROM reports")


def test_migration(tmp_path, monkeypatch):
    monkeypatch.setenv("HYDRA_DB", str(tmp_path / "copy.db"))
    store.initialize_file()
    store.initialize_file()
    now = datetime(2026, 12, 15, 7, tzinfo=timezone.utc)
    assert len(store.load_active_reports(now)) == 3
    assert store.load_active_reports(now + timedelta(days=1)) == []


def test_health(client):
    assert client.get("/").status_code == 200
    assert client.get("/roads.json").json()[1]
    assert client.get("/health").json()["excluded_edges"] == 1677


def test_access():
    blocked = restricted_ways()
    assert all(drivable(d, blocked) for u, v, d in app.state.router.g.edges(data=True))
    for k, v in [
        ("access", "private"),
        ("highway", ["residential", "path"]),
        ("osmid", list(blocked)[:1]),
    ]:
        assert not drivable({**dict(highway="residential", osmid=1), k: v}, blocked)


def test_decay():
    now = datetime.now(timezone.utc)
    assert store.calculate_decayed_risk(0.8, now, now + timedelta(hours=12)) == (
        0.4,
        12,
    )


def test_expiry(client):
    r = client.post("/hazards", json=report).json()["report"]
    expiry = datetime.fromisoformat(r["expires_at"])
    assert len(store.load_active_reports(expiry - timedelta(microseconds=1))) == 1
    assert not store.load_active_reports(expiry)


@pytest.mark.parametrize(
    "key,value,status",
    [
        ("radius", 0, 422),
        ("radius", 2001, 422),
        ("expiry_hours", 0, 422),
        ("expiry_hours", 169, 422),
        ("latitude", 99, 422),
        ("longitude", -181, 422),
        ("severity", 1.2, 422),
        ("longitude", 0, 400),
    ],
)
def test_validation(client, key, value, status):
    assert client.post("/hazards", json={**report, key: value}).status_code == status
    assert not store.load_active_reports()


def test_comparison(client):
    data = client.post("/routes", json=trip).json()
    a = data["shortest_route"]
    assert a == data["risk_aware_route"] and a["average_risk"] == 0
    assert a["distance"] == pytest.approx(1696.46, abs=0.01)
    assert len(a["coordinates"]) > a["nodes"]
    r = client.post("/hazards", json=report).json()["report"]
    store.initialize_file()
    item = client.get("/hazards").json()["reports"][0]
    assert item["source_type"] == "manual" and item["report_id"] == r["report_id"]
    data = client.post("/routes", json=trip).json()
    a, b = data["shortest_route"], data["risk_aware_route"]
    print(
        "Single report:",
        a["distance"],
        b["distance"],
        a["average_risk"],
        b["average_risk"],
    )
    assert b["distance"] == pytest.approx(1827.4, abs=0.01)
    assert b["average_risk"] < a["average_risk"]
    assert b["cost"] <= a["distance"] * (1 + 3 * a["average_risk"])


def test_same_node(client):
    assert (
        client.post(
            "/routes",
            json=dict(
                trip, destination_latitude=START[0], destination_longitude=START[1]
            ),
        ).status_code
        == 400
    )


def test_distant(client):
    assert client.post("/routes", json=dict(trip, start_longitude=0)).status_code == 400


def test_disconnected(client):
    g = app.state.router.g
    from pyproj import Transformer

    t = Transformer.from_crs(g.graph["crs"], 4326, always_xy=True)
    components = list(nx.weakly_connected_components(g))
    points = []
    for component in components:
        for node in component:
            point = g.nodes[node]
            lon, lat = t.transform(point["x"], point["y"])
            if 17.435 <= lat <= 17.462 and 78.377 <= lon <= 78.406:
                points.append(point)
                break
        if len(points) == 2:
            break
    (x, y), (a, b) = [t.transform(p["x"], p["y"]) for p in points]
    assert (
        client.post(
            "/routes",
            json=dict(
                start_latitude=y,
                start_longitude=x,
                destination_latitude=b,
                destination_longitude=a,
            ),
        ).status_code
        == 404
    )


def test_concurrent_writes(client):
    with ThreadPoolExecutor(6) as pool:
        assert all(
            r.status_code == 200
            for r in pool.map(lambda i: client.post("/hazards", json=report), range(12))
        )
    assert len({x["report_id"] for x in store.load_active_reports()}) == 12


def test_isolation():
    def evaluate(i):
        reports = [dict(report, current_risk=0.95)] if i else []
        return (
            app.state.router.compare(START, DESTINATION, reports)["shortest_route"][
                "average_risk"
            ]
            > 0
        )

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(evaluate, [0, 1] * 8)) == [False, True] * 8


def test_demo():
    store.add_demo_reports()
    store.add_demo_reports()
    assert len(store.load_active_reports()) == 2
