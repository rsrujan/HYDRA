from unittest.mock import Mock

import networkx as nx
import pytest
from fastapi.testclient import TestClient

from backend.api.main import app, water_snapshot
from backend.engine import hazard_manager
from backend.engine import water_proximity as service

TRIP = dict(start_latitude=17.4483, start_longitude=78.3915,
            destination_latitude=17.455, destination_longitude=78.4)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("water")
    with pytest.MonkeyPatch.context() as m:
        m.setenv("HYDRA_DB", str(root / "reports.sqlite3"))
        m.setattr(hazard_manager, "HAZARD_FILE", root / "empty.csv")
        with TestClient(app) as c:
            yield c


@pytest.fixture(autouse=True)
def reset_cache():
    water_snapshot.cache_clear()
    yield
    water_snapshot.cache_clear()


def test_inventory_and_default_route(client, monkeypatch):
    read = Mock(wraps=service.extract_water)
    monkeypatch.setattr(service, "extract_water", read)
    data = client.get("/water/features").json()
    assert data["type"] == "FeatureCollection"
    assert "OpenStreetMap" in data["attribution"]
    assert len(data["features"]) == 11
    result = client.post("/water/proximity", json=TRIP).json()
    assert result["route_type"] == "shortest"
    assert result["affects_routing"] is False
    assert result["nearest_by_kind"]["water"]["distance_m"] == pytest.approx(298.68, abs=.1)
    read.assert_called_once()


def test_alternative(client):
    assert client.post("/hazards", json=dict(latitude=17.4496259, longitude=78.3958652,
                       radius=110, severity=.95, expiry_hours=24)).is_success
    routes = client.post("/routes", json=TRIP).json()
    result = client.post("/water/proximity", json=dict(TRIP, route_type="risk_aware")).json()
    coords = result["route_coordinates"]
    assert coords == routes["risk_aware_route"]["coordinates"]
    assert coords != routes["shortest_route"]["coordinates"]
    assert result["nearest_by_kind"] == service.route_proximity(coords, water_snapshot())["nearest_by_kind"]


@pytest.mark.parametrize("changes,status", [
    ({"route_type": "other"}, 422), ({"destination_latitude": 100}, 422),
    ({"start_longitude": 0}, 400), ({"extra": 1}, 422),
])
def test_invalid(client, changes, status):
    assert client.post("/water/proximity", json={**TRIP, **changes}).status_code == status


def test_outage_recovery(client, monkeypatch):
    mock = Mock(side_effect=[OSError("private path"), {"features": [], "attribution": "test"}])
    monkeypatch.setattr(service, "extract_water", mock)
    response = client.get("/water/features")
    assert response.status_code == 503 and "private" not in response.text
    assert client.post("/routes", json=TRIP).is_success
    result = client.post("/water/proximity", json=TRIP).json()
    assert all(item is None for item in result["nearest_by_kind"].values())
    assert mock.call_count == 2


def test_no_path(client, monkeypatch):
    monkeypatch.setattr(app.state.router, "compare", Mock(side_effect=nx.NetworkXNoPath()))
    assert client.post("/water/proximity", json=TRIP).status_code == 404
