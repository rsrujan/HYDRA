from datetime import datetime
from unittest.mock import Mock

import pytest
import requests
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.services import weather_backup as backup, weather_service, rainfall_service

LOC = {"tz_id": "Asia/Kolkata", "lat": 17.45, "lon": 78.39}
NOW = datetime.fromisoformat("2026-12-18T02:30+05:30")


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("WEATHERAPI_KEY", "test-only")
    monkeypatch.setattr(backup, "_cache", {})
    monkeypatch.setattr(backup, "_pause_until", 0)
    monkeypatch.setattr(backup, "datetime", Mock(wraps=datetime))
    backup.datetime.now.return_value = NOW
    request = Mock()
    monkeypatch.setattr(backup.requests, "get", request)
    request.return_value.status_code = 200
    request.return_value.json.return_value = {
        "location": LOC.copy(),
        "current": {"last_updated": "2026-12-18 2:15", "temp_c": 25,
                    "humidity": 51, "precip_mm": 0},
    }
    for module, name in [(weather_service, "get_weather"),
                         (rainfall_service, "get_recent_rainfall")]:
        monkeypatch.setattr(module, name, Mock(side_effect=weather_service.ForecastCooldown()))
    return request


def test_key_optional(provider, monkeypatch):
    monkeypatch.delenv("WEATHERAPI_KEY")
    assert backup.current() is backup.history() is None
    provider.assert_not_called()


def test_weather_opt_in_and_cache(provider):
    client = TestClient(app)
    assert client.get("/weather").status_code == 503
    provider.assert_not_called()
    result = client.get("/weather?display_backup=true").json()
    assert result["source"] == "WeatherAPI.com" and result["fallback"]
    assert result["current"]["precipitation"] == 0
    assert result["current"]["rain"] is result["current"]["showers"] is None
    assert result["affects_routing"] is False
    assert backup.current()["current"]["relative_humidity_2m"] == 51
    assert provider.call_count == 1
    assert provider.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize("key,value", [
    ("last_updated", "2026-12-17 23:00"), ("last_updated", "2026-12-18 03:00"),
    ("precip_mm", -1), ("humidity", 101), ("temp_c", float("nan")),
    ("humidity", False), ("temp_c", None),
])
def test_bad_current(provider, key, value):
    provider.return_value.json.return_value["current"][key] = value
    assert backup.current() is None


def test_wrong_location(provider):
    provider.return_value.json.return_value["location"]["lat"] = 0
    assert backup.current() is None


@pytest.mark.parametrize("status", [401, 403, 429])
def test_shared_cooldown(provider, status, caplog):
    provider.return_value.status_code = status
    provider.return_value.headers = {"Retry-After": "600"}
    assert backup.current() is backup.history() is None
    assert provider.call_count == 1
    assert "test-only" not in caplog.text


def test_private_timeout(provider, caplog):
    provider.side_effect = requests.Timeout("secret=test-only")
    response = TestClient(app).get("/weather?display_backup=true")
    assert response.status_code == 503
    assert "test-only" not in caplog.text + response.text


def history_response(url, *, params, **kwargs):
    date = params["dt"]
    rows = [{"time": f"{date} {h:02}:00", "precip_mm": 1 if date.endswith("17") else 2}
            for h in range(24)]
    if date.endswith("18"):
        rows[2]["precip_mm"] = 500
    response = Mock(status_code=200)
    response.json.return_value = {"location": LOC, "forecast": {
        "forecastday": [{"date": date, "hour": rows}]}}
    return response


def test_midnight_history_excludes_current_hour(provider):
    provider.side_effect = history_response
    client = TestClient(app)
    result = client.get("/rainfall?display_backup=true").json()
    assert result["precipitation_mm"] == {"3": 5, "6": 8, "24": 26}
    assert result["last_hour_label"] == "2026-12-18T01:00"
    assert "exposure" not in result and "rainfall_3h_mm" not in result
    assert client.get("/rainfall").status_code == 503
    assert backup.history()["precipitation_mm"]["3"] == 5
    assert provider.call_count == 2


@pytest.mark.parametrize("hour", [22, 23])
def test_gaps(provider, hour):
    def gap(url, **kwargs):
        response = history_response(url, **kwargs)
        if kwargs["params"]["dt"].endswith("17"):
            response.json.return_value["forecast"]["forecastday"][0]["hour"].pop(hour)
        return response
    provider.side_effect = gap
    result = backup.history()
    if hour == 23:
        assert result is None
    else:
        assert result["precipitation_mm"] == {"3": 5, "6": None, "24": None}
