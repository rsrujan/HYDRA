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


@pytest.fixture(autouse=True)
def fresh_rain_cache():
    service._rain_snapshot.cache_clear()
    yield
    service._rain_snapshot.cache_clear()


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


@pytest.fixture
def full_day(data):
    end = NOW.replace(minute=0, tzinfo=None)
    # Hourly totals 1 through 24, followed by an unfinished hour.
    data["hourly"] = {
        "time": [(end - i * service.HOUR).isoformat(timespec="minutes")
                 for i in range(23, -2, -1)],
        "rain": list(range(24)) + [999],
        "showers": [1] * 25,
    }
    return data


def test_complete_windows(full_day):
    result = service.summarize_rainfall(full_day, NOW)
    assert result["rainfall_3h_mm"] == 69
    assert result["rainfall_6h_mm"] == 129
    assert result["rainfall_24h_mm"] == 300
    assert len(result["hourly_mm_by_end"]) == 3
    assert result["window_start_by_hours"]["24"] == "2026-12-15T01:00"
    assert result["unavailable_hours"] == []


@pytest.mark.parametrize("index,expected_6h", [(0, 129), (18, None), (20, None)])
def test_gap_only_affects_containing_windows(full_day, index, expected_6h):
    for column in full_day["hourly"].values():
        column.pop(index)
    result = service.summarize_rainfall(full_day, NOW)
    assert result["rainfall_3h_mm"] == 69
    assert result["rainfall_6h_mm"] == expected_6h
    assert result["rainfall_24h_mm"] is None
    assert len(result["unavailable_hours"]) == 1


def test_invalid_old_value(full_day):
    full_day["hourly"]["showers"][17] = -1
    result = service.summarize_rainfall(full_day, NOW)
    assert result["rainfall_6h_mm"] == 129
    assert result["rainfall_24h_mm"] is None


def test_dry_full_day(full_day):
    for field in ("rain", "showers"):
        full_day["hourly"][field] = [0] * 25
    result = service.summarize_rainfall(full_day, NOW)
    assert all(result[f"rainfall_{n}h_mm"] == 0 for n in (3, 6, 24))


def test_input_order_is_irrelevant(full_day):
    for column in full_day["hourly"].values():
        column.reverse()
    assert service.summarize_rainfall(full_day, NOW)["rainfall_6h_mm"] == 129


def test_practice_intensities(full_day):
    # Oldest 18 hours total 24 mm, then 30 mm over 3 h, then 90 mm over 3 h.
    rows = full_day["hourly"]
    rows["rain"] = [0] * 17 + [24, 10, 10, 10, 30, 30, 30, 999]
    rows["showers"] = [0] * 25
    result = service.summarize_rainfall(full_day, NOW)
    assert result["average_intensity_mm_per_hour"] == {"3": 30, "6": 20, "24": 6}
    assert result["affects_routing"] is False


def test_average_includes_dry_hours(full_day):
    rows = full_day["hourly"]
    rows["rain"] = [0] * 25
    rows["showers"] = [0] * 23 + [1, 999]
    result = service.summarize_rainfall(full_day, NOW)
    assert result["average_intensity_mm_per_hour"] == {
        "3": 0.333, "6": 0.167, "24": 0.042
    }


def test_zero_intensity(full_day):
    for key in ("rain", "showers"):
        full_day["hourly"][key] = [0] * 25
    result = service.summarize_rainfall(full_day, NOW)
    assert result["average_intensity_mm_per_hour"] == {"3": 0, "6": 0, "24": 0}


def test_missing_old_hours_do_not_imply_zero(data):
    result = service.summarize_rainfall(data, NOW)
    assert result["average_intensity_mm_per_hour"] == {"3": 15, "6": None, "24": None}


def test_gap_outside_last_six_hours(full_day):
    full_day["hourly"]["rain"][0] = None
    result = service.summarize_rainfall(full_day, NOW)
    assert result["average_intensity_mm_per_hour"] == {"3": 23, "6": 21.5, "24": None}


def test_rain_cache_isolated_and_hour_bounded(data, monkeypatch):
    request = Mock()
    request.return_value.json.return_value = data
    monkeypatch.setattr(service, "_request", request)
    clock = Mock()
    clock.now.return_value = NOW
    monkeypatch.setattr(service, "datetime", clock)
    monkeypatch.setattr(service, "monotonic", lambda: 0)
    service.get_recent_rainfall()["rainfall_3h_mm"] = 999
    assert service.get_recent_rainfall()["rainfall_3h_mm"] == 45
    assert request.call_count == 1
    monkeypatch.setattr(service, "monotonic", lambda: 301)
    service.get_recent_rainfall()
    assert request.call_count == 2
    clock.now.return_value = NOW + service.HOUR
    request.side_effect = requests.Timeout()
    with pytest.raises(service.WeatherUnavailable):
        service.get_recent_rainfall()
    assert request.call_count == 3
