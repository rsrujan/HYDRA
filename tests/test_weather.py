from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
import requests

from backend.services import weather_service as service


@pytest.fixture
def source(monkeypatch):
    service._fetch.cache_clear()
    payload = dict(
        latitude=17.469244,
        longitude=78.35907,
        elevation=574.0,
        timezone="Asia/Kolkata",
        utc_offset_seconds=19800,
        current_units=dict(service.UNITS),
        current=dict(
            time="2026-12-16T12:30",
            interval=900,
            temperature_2m=28.2,
            relative_humidity_2m=42,
            precipitation=0.0,
            rain=0.0,
            showers=0.0,
        ),
    )
    get = Mock()
    get.return_value.json.return_value = payload
    monkeypatch.setattr(service.requests, "get", get)
    clock = Mock(wraps=datetime)
    clock.now.return_value = datetime(
        2026, 12, 16, 12, 35, tzinfo=timezone(timedelta(hours=5, minutes=30))
    )
    monkeypatch.setattr(service, "datetime", clock)
    monkeypatch.setattr(service, "monotonic", lambda: 0)
    yield payload, get
    service._fetch.cache_clear()


def test_user_sample_and_cache(source, monkeypatch):
    data, get = source
    w = service.get_weather()
    assert w.requested == (17.4483, 78.3915)
    assert (w.latitude, w.longitude) == (17.469244, 78.35907)
    assert w.current.interval == 900 and w.current.precipitation == 0
    assert service.get_weather() == w and get.call_count == 1
    monkeypatch.setattr(service, "monotonic", lambda: 301)
    data["current"].update(precipitation=3.0, rain=2.0, showers=1.0)
    assert service.get_weather().current.precipitation == 3.0 and get.call_count == 2


@pytest.mark.parametrize(
    "key,value",
    [
        ("precipitation", None),
        ("rain", -1),
        ("showers", float("nan")),
        ("relative_humidity_2m", 101),
        ("time", "2026-12-16T10:00"),
        ("time", "bad"),
    ],
)
def test_invalid_weather(source, key, value):
    source[0]["current"][key] = value
    with pytest.raises(service.WeatherUnavailable):
        service.get_weather()


def test_invalid_units(source):
    source[0]["current_units"]["precipitation"] = "inch"
    with pytest.raises(service.WeatherUnavailable):
        service.get_weather()


@pytest.mark.parametrize(
    "error", [requests.Timeout(), requests.HTTPError(), ValueError()]
)
def test_failure_is_not_cached(source, error):
    _, get = source
    if isinstance(error, ValueError):
        get.return_value.json.side_effect = [error, source[0]]
    elif isinstance(error, requests.Timeout):
        get.side_effect = [error, get.return_value]
    else:
        get.return_value.raise_for_status.side_effect = [error, None]
    with pytest.raises(service.WeatherUnavailable):
        service.get_weather()
    assert service.get_weather().current.temperature_2m == 28.2
