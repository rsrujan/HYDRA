from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
import requests

from backend.services import rainfall_service as service

NOW = datetime.fromisoformat("2026-12-16T01:42:00+05:30")


@pytest.fixture
def data():
    return {
        "timezone": "Asia/Kolkata",
        "utc_offset_seconds": 19800,
        "hourly_units": {"rain": "mm", "showers": "mm", "time": "iso8601"},
        "hourly": {
            "time": ["2026-12-15T23:00", "2026-12-16T00:00",
                     "2026-12-16T01:00", "2026-12-16T02:00"],
            "rain": [10, 18, 15, 99],
            "showers": [0, 2, 0, 99],
        },
    }


def test_midnight_and_future_exclusion(data):
    result = service.summarize_rainfall(data, NOW.astimezone(timezone.utc))
    assert result["start"] == "2026-12-15T22:00"
    assert result["end"] == "2026-12-16T01:00"
    assert result["rainfall_3h_mm"] == 45
    assert not result["affects_routing"]


def test_dry(data):
    for field in ("rain", "showers"):
        data["hourly"][field] = [0] * 4
    assert service.summarize_rainfall(data, NOW)["rainfall_3h_mm"] == 0


@pytest.mark.parametrize("bad", [None, -1, True, "5", float("nan"), float("inf")])
def test_invalid_amount(data, bad):
    data["hourly"]["rain"][1] = bad
    with pytest.raises(service.WeatherUnavailable):
        service.summarize_rainfall(data, NOW)


@pytest.mark.parametrize("issue", ["unit", "zone", "gap", "duplicate", "length"])
def test_invalid_input(data, issue):
    rows = data["hourly"]
    if issue == "unit":
        data["hourly_units"]["rain"] = "inch"
    elif issue == "zone":
        data["timezone"] = "GMT"
    elif issue == "gap":
        rows["time"][1] = "2026-12-15T22:00"
    elif issue == "duplicate":
        rows["time"][3] = rows["time"][1]
    else:
        rows["rain"].pop()
    with pytest.raises(service.WeatherUnavailable):
        service.summarize_rainfall(data, NOW)


def test_request(data, monkeypatch):
    request = Mock()
    request.return_value.json.return_value = data
    monkeypatch.setattr(service, "_request", request)
    clock = Mock()
    clock.now.return_value = NOW
    monkeypatch.setattr(service, "datetime", clock)
    assert service.get_recent_rainfall()["rainfall_3h_mm"] == 45
    assert request.call_args.args[0]["past_days"] == 1


def test_timeout(monkeypatch):
    monkeypatch.setattr(service, "_request", Mock(side_effect=requests.Timeout()))
    with pytest.raises(service.WeatherUnavailable):
        service.get_recent_rainfall()
