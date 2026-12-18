import sqlite3
from unittest.mock import Mock

import networkx as nx
import pytest
from fastapi.testclient import TestClient

from backend.api import main
from backend.engine import hazard_manager

URL = "/routes/environmental"
TRIP = dict(start_latitude=17.4483, start_longitude=78.3915,
            destination_latitude=17.455, destination_longitude=78.4)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("env_api")
    load = main.segment_cache.load
    with pytest.MonkeyPatch.context() as m:
        m.setenv("HYDRA_DB", str(root / "reports.sqlite3"))
        m.setattr(hazard_manager, "HAZARD_FILE", root / "empty.csv")
        m.setattr(main.segment_cache, "load", lambda: load(root / "cache"))
        with TestClient(main.app) as c:
            yield c


def test_database_and_compatibility(client, monkeypatch):
    assert client.post(URL, json=TRIP).json()["report_count"] == 0
    response = client.post("/hazards", json=dict(latitude=17.4496259, longitude=78.3958652,
                                                severity=0.95, radius=110, expiry_hours=24))
    assert response.status_code in (200, 201)
    try:
        reports = main.load_active_reports()
        assert len(reports) == 1
        reader = Mock(return_value=reports)
        monkeypatch.setattr(main, "load_active_reports", reader)
        before = client.post("/routes", json=TRIP).json()
        reader.reset_mock()
        data = client.post(URL, json=TRIP).json()
        reader.assert_called_once_with()
        assert data["report_count"] == 1 and data["factor"] == 0
        assert data["experimental"] and not data["affects_routing"]
        assert data["same_as_risk_aware"]
        routes = data["routes"]
        assert routes["environmental"] == routes["risk_aware"]
        for name in ("shortest", "risk_aware"):
            assert routes[name]["coordinates"] == before[name + "_route"]["coordinates"]
            assert "edges" not in routes[name]
        result = client.post(URL, json=dict(TRIP, factor=5)).json()
        assert not result["same_as_risk_aware"]
        assert result["routes"]["environmental"]["combined_cost"] < result["routes"]["risk_aware"]["combined_cost"]
        assert client.post("/routes", json=TRIP).json() == before
        assert client.post("/routes", json=dict(TRIP, factor=5)).status_code == 422
    finally:
        with hazard_manager.connect() as db:
            db.execute("UPDATE reports SET expires_at=reported_at")
    monkeypatch.setattr(main, "load_active_reports", hazard_manager.load_active_reports)
    assert client.post(URL, json=TRIP).json()["report_count"] == 0


@pytest.mark.parametrize("change", [dict(factor=-1), dict(factor=11), dict(factor=True),
                                    dict(factor="5"), dict(layer="rain"), dict(extra=0),
                                    dict(start_latitude=False), dict(destination_longitude=200)])
def test_validation(client, change):
    assert client.post(URL, json=dict(TRIP, **change)).status_code == 422


@pytest.mark.parametrize("change", [dict(start_latitude=15), dict(destination_latitude=17.4483,
                                                                destination_longitude=78.3915)])
def test_bad_trip(client, monkeypatch, change):
    cache = Mock()
    monkeypatch.setattr(main.segment_cache, "load", cache)
    assert client.post(URL, json=dict(TRIP, **change)).status_code == 400
    cache.assert_not_called()


@pytest.mark.parametrize("layer", ["water", "stream", "wetland"])
def test_layers(client, layer):
    result = client.post(URL, json=dict(TRIP, layer=layer, factor=10))
    assert result.status_code == 200
    assert result.json()["layer"] == layer


def test_missing_layer(client, monkeypatch):
    monkeypatch.setattr(main.segment_cache, "load", lambda: ([{"hotspot_proximity": None}], "hit"))
    result = client.post(URL, json=dict(TRIP, layer="hotspot"))
    assert result.status_code == 503
    assert "hotspot" in result.json()["detail"]


@pytest.mark.parametrize("error", [OSError("private"), ValueError("private")])
def test_cache_failure(client, monkeypatch, error):
    monkeypatch.setattr(main.segment_cache, "load", Mock(side_effect=error))
    result = client.post(URL, json=TRIP)
    assert result.status_code == 503 and "private" not in result.text
    assert client.post("/routes", json=TRIP).status_code == 200


def test_disconnected(client, monkeypatch):
    monkeypatch.setattr(main.environmental_route, "compare", Mock(side_effect=nx.NetworkXNoPath))
    assert client.post(URL, json=TRIP).status_code == 404


def test_db_failure(client, monkeypatch):
    monkeypatch.setattr(main, "load_active_reports", Mock(side_effect=sqlite3.Error("private")))
    result = client.post(URL, json=TRIP)
    assert result.status_code == 503 and "private" not in result.text
