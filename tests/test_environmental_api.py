from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.api import main
from backend.engine import hazard_manager
from backend.engine.terrain_slope import demo_samples

URL = "/environmental-assessment"
TRIP = dict(start_latitude=17.4483, start_longitude=78.3915,
            destination_latitude=17.455, destination_longitude=78.4)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("assessment")
    with pytest.MonkeyPatch.context() as m:
        m.setenv("HYDRA_DB", str(root / "reports.sqlite3"))
        m.setattr(hazard_manager, "HAZARD_FILE", root / "empty.csv")
        with TestClient(main.app) as c:
            yield c


@pytest.fixture(autouse=True)
def services(monkeypatch):
    heights = Mock(side_effect=lambda samples: [570] * len(samples))
    rain = Mock(return_value=dict(
        source="test", requested=[17.4483, 78.3915], end="2026-12-16T22:00",
        rainfall_3h_mm=0, rainfall_6h_mm=0, rainfall_24h_mm=0,
        average_intensity_mm_per_hour={"3": 0, "6": 0, "24": 0}))
    monkeypatch.setattr(main.elevation_service, "get_elevations", heights)
    monkeypatch.setattr(main.rainfall_service, "get_recent_rainfall", rain)
    monkeypatch.setattr(main.hotspot_proximity, "reviewed", lambda: {})
    monkeypatch.setattr(main, "load_active_reports", lambda: [])
    return heights, rain


def test_recorded_trip(client, services):
    heights, rain = services
    heights.side_effect = None
    heights.return_value = [p["elevation_m"] for p in demo_samples()]
    before = client.post("/routes", json=TRIP).json()
    response = client.post(URL, json=TRIP)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["sample_count"] == len(body["samples"]) == 18
    assert body["experimental"] and not body["affects_routing"]
    assert body["missing_counts"] == dict(rainfall=0, terrain=3, water=0, hotspot=18)
    sample = body["samples"][3]
    assert sample["rainfall"] == 0 and sample["hotspot"] is None
    assert sample["available_weight"] == 0.9
    assert sample["experimental_score"] == pytest.approx(0.224634)
    assert "flood_label" not in sample
    assert client.post("/routes", json=TRIP).json() == before
    heights.assert_called_once()
    rain.assert_called_once()


@pytest.mark.parametrize("kind", ["shortest", "risk_aware"])
def test_geometry(client, monkeypatch, kind):
    monkeypatch.setattr(main, "load_active_reports", lambda: [
        dict(latitude=17.4496259, longitude=78.3958652, radius=110, current_risk=0.95)])
    routes = client.post("/routes", json=TRIP).json()
    assert routes["shortest_route"]["coordinates"] != routes["risk_aware_route"]["coordinates"]
    body = client.post(URL, json=dict(TRIP, route_type=kind)).json()
    assert body["route_coordinates"] == routes[kind + "_route"]["coordinates"]
    assert all(s["route_type"] == kind for s in body["samples"])


def test_partial_rain(client, services):
    rain = services[1].return_value
    rain["rainfall_24h_mm"] = None
    rain["average_intensity_mm_per_hour"]["24"] = None
    body = client.post(URL, json=TRIP).json()
    assert body["missing_counts"]["rainfall"] == body["sample_count"]
    assert all(s["rainfall"] is None for s in body["samples"])


@pytest.mark.parametrize("change,status", [
    (dict(route_type="fastest"), 422), (dict(weights={}), 422),
    (dict(start_latitude=0), 400), (dict(start_latitude=100), 422)])
def test_reject_before_external_calls(client, services, change, status):
    assert client.post(URL, json=TRIP | change).status_code == status
    for service in services:
        service.assert_not_called()


@pytest.mark.parametrize("failure", ["terrain", "rain", "register"])
def test_unavailable(client, services, monkeypatch, failure):
    if failure == "terrain":
        services[0].side_effect = main.elevation_service.ElevationUnavailable("private")
    elif failure == "rain":
        services[1].side_effect = main.weather_service.WeatherUnavailable("private")
    else:
        monkeypatch.setattr(main.hotspot_proximity, "reviewed", Mock(side_effect=OSError("private")))
    result = client.post(URL, json=TRIP)
    assert result.status_code == 503
    assert "private" not in result.text
