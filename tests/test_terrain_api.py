from unittest.mock import Mock

import networkx as nx
import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.engine import hazard_manager
from backend.engine.terrain_slope import demo_samples
from backend.services import elevation_service as service

TRIP = dict(start_latitude=17.4483, start_longitude=78.3915,
            destination_latitude=17.455, destination_longitude=78.4)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("terrain")
    with pytest.MonkeyPatch.context() as m:
        m.setenv("HYDRA_DB", str(root / "reports.sqlite3"))
        m.setattr(hazard_manager, "HAZARD_FILE", root / "empty.csv")
        with TestClient(app) as c:
            yield c


@pytest.fixture
def heights(monkeypatch):
    fetch = Mock(side_effect=lambda samples: [570] * len(samples))
    monkeypatch.setattr(service, "get_elevations", fetch)
    return fetch


def test_recorded_profile(client, heights):
    heights.side_effect = None
    heights.return_value = [p["elevation_m"] for p in demo_samples()]
    response = client.post("/terrain", json=TRIP)
    assert response.status_code == 200
    heights.assert_called_once()
    result = response.json()
    assert result["route_type"] == "shortest"
    assert result["affects_routing"] is False
    assert result["profile"]["sample_count"] == 18
    assert result["profile"]["min_elevation_m"] == 562
    assert result["profile"]["max_elevation_m"] == 578
    assert result["slopes"]["segment_count"] == 17
    assert result["slopes"]["ascent_m"] == 18
    assert result["slopes"]["descent_m"] == 23
    lows = result["low_points"]["candidates"]
    assert [c["relative_depth_m"] for c in lows] == [2, 2, 1, 3]
    for key, i in [("start", 13), ("end", 14)]:
        point = result["profile"]["samples"][i]
        assert lows[-1][key] == {k: point[k] for k in ("latitude", "longitude")}


def test_risk_aware_geometry(client, heights):
    report = dict(latitude=17.4496259, longitude=78.3958652, radius=110,
                  severity=0.95, expiry_hours=24)
    assert client.post("/hazards", json=report).is_success
    routes = client.post("/routes", json=TRIP).json()
    result = client.post("/terrain", json=dict(TRIP, route_type="risk_aware")).json()
    coords = result["route_coordinates"]
    assert coords == routes["risk_aware_route"]["coordinates"]
    assert coords != routes["shortest_route"]["coordinates"]
    heights.assert_called_once_with(service.sample_route(app.state.router, coords))
    assert result["low_points"]["candidate_count"] == 0


def test_short_custom_trip(client, heights):
    router = app.state.router
    u, v, _ = next((u, v, d) for u, v, d in router.g.edges(data=True)
                   if 40 < d["length"] < 90 and u != v)
    def xy(node):
        point = router.g.nodes[node]
        return router.reverse(point["x"], point["y"])
    x, y = xy(u)
    lon, lat = xy(v)
    result = client.post("/terrain", json=dict(
        start_latitude=y, start_longitude=x, destination_latitude=lat,
        destination_longitude=lon)).json()
    assert result["slopes"]["segment_count"] == 1
    assert result["low_points"]["candidate_count"] is None
    assert result["low_points"]["candidates"] is None


@pytest.mark.parametrize("changes,status", [
    ({"route_type": "unknown"}, 422), ({"start_latitude": 100}, 422),
    ({"start_longitude": 0}, 400), ({"extra": 1}, 422),
    ({"destination_latitude": 17.4483, "destination_longitude": 78.3915}, 400),
])
def test_invalid_trip(client, heights, changes, status):
    assert client.post("/terrain", json={**TRIP, **changes}).status_code == status
    heights.assert_not_called()


def test_disconnected(client, heights, monkeypatch):
    monkeypatch.setattr(app.state.router, "compare", Mock(side_effect=nx.NetworkXNoPath()))
    assert client.post("/terrain", json=TRIP).status_code == 404
    heights.assert_not_called()


def test_outage_keeps_routing_available(client, heights):
    heights.side_effect = service.ElevationUnavailable("provider details")
    response = client.post("/terrain", json=TRIP)
    assert response.status_code == 503
    assert response.json() == {"detail": "Terrain unavailable. Try again later."}
    assert client.post("/routes", json=TRIP).is_success
    heights.assert_called_once()
