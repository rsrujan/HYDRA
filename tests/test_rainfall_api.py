from datetime import datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.services import rainfall_service as service


@pytest.fixture
def fetch(monkeypatch):
    loader = Mock()
    monkeypatch.setattr(service, "get_recent_rainfall", loader)
    return loader


def summary(rain):
    data = {
        "timezone": "Asia/Kolkata",
        "utc_offset_seconds": 19800,
        "hourly_units": {"time": "iso8601", "rain": "mm", "showers": "mm"},
        "hourly": {
            "time": [f"2026-12-16T{hour:02}:00" for hour in range(24)],
            "rain": rain,
            "showers": [0] * 24,
        },
    }
    return service.summarize_rainfall(data, datetime.fromisoformat("2026-12-16T23:15+05:30"))


def test_one_snapshot_for_all_metrics(fetch):
    fetch.return_value = summary([20] + [0] * 17 + [10, 10, 10, 10, 20, 20])
    response = TestClient(app).get("/rainfall")
    assert response.status_code == 200
    fetch.assert_called_once_with()
    body = response.json()
    assert [body[f"rainfall_{h}h_mm"] for h in (3, 6, 24)] == [50, 80, 100]
    assert body["average_intensity_mm_per_hour"] == {"3": 16.667, "6": 13.333, "24": 4.167}
    exposure = body["exposure"]
    assert exposure["end"] == body["end"] == "2026-12-16T23:00"
    assert exposure["weighted_mm"] == 72
    assert exposure["exposure_score"] == pytest.approx(0.72)
    assert exposure["experimental"] is True
    assert body["affects_routing"] is exposure["affects_routing"] is False


def test_missing_history_preserves_recent_totals(fetch):
    fetch.return_value = summary([None] + [1] * 23)
    response = TestClient(app).get("/rainfall")
    assert response.status_code == 200
    body = response.json()
    assert body["rainfall_6h_mm"] == 6
    assert body["rainfall_24h_mm"] is None
    assert body["average_intensity_mm_per_hour"]["24"] is None
    assert body["exposure"]["missing_windows_hours"] == [24]
    assert body["exposure"]["exposure_score"] is None


def test_complete_dry_history(fetch):
    fetch.return_value = summary([0] * 24)
    assert TestClient(app).get("/rainfall").json()["exposure"]["exposure_score"] == 0


def test_unavailable_does_not_leak_provider_details(fetch):
    fetch.side_effect = service.WeatherUnavailable("private provider details")
    response = TestClient(app).get("/rainfall")
    assert response.status_code == 503
    assert response.json() == {"detail": "Rainfall unavailable. Try again later."}


def test_inconsistent_totals(fetch):
    fetch.return_value = {**summary([1] * 24), "rainfall_6h_mm": 2}
    assert TestClient(app).get("/rainfall").status_code == 503
