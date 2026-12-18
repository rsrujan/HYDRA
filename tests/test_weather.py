from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
import requests

from backend.services import weather_service as service


@pytest.fixture
def source(monkeypatch):
    service._fetch.cache_clear()
    monkeypatch.setattr(service, "_retry_at", 0.0)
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
    monkeypatch.setattr(service, "sleep", Mock())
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
        get.side_effect = [error] * 3 + [get.return_value]
    else:
        get.return_value.raise_for_status.side_effect = [error, None]
    with pytest.raises(service.WeatherUnavailable):
        service.get_weather()
    assert service.get_weather().current.temperature_2m == 28.2


def http_failure(code, delay=None):
    response = requests.Response()
    response.status_code = code
    if delay is not None:
        response.headers["Retry-After"] = delay
    return requests.HTTPError(response=response)


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_retry_status(source, code):
    _, get = source
    get.return_value.raise_for_status.side_effect = [http_failure(code), None]
    assert service.get_weather().current.temperature_2m == 28.2
    service.sleep.assert_called_once_with(1)
    assert get.call_count == 2


@pytest.mark.parametrize(
    "error",
    [
        http_failure(429),
        http_failure(400),
        http_failure(401),
        http_failure(429, "90"),
        http_failure(503, "invalid"),
        requests.exceptions.SSLError(),
    ],
)
def test_fail_fast(source, error):
    _, get = source
    get.side_effect = error
    with pytest.raises(service.WeatherUnavailable):
        service.get_weather()
    assert get.call_count == 1
    service.sleep.assert_not_called()


def test_recovery(source):
    _, get = source
    get.side_effect = [requests.Timeout(), requests.ConnectionError(), get.return_value]
    assert service.get_weather().current.rain == 0
    assert [c.args[0] for c in service.sleep.call_args_list] == [1, 2]


@pytest.mark.parametrize("header,delay", [
    ("3", 300), ("900", 900), ("bad", 300), (None, 300),
    ("Wed, 16 Dec 2026 07:15:00 GMT", 600),
])
def test_retry_after(source, monkeypatch, header, delay):
    from backend.services import rainfall_service as rain

    rain._rain_snapshot.cache_clear()
    _, get = source
    get.side_effect = [http_failure(429, header), get.return_value]
    with pytest.raises(service.WeatherUnavailable):
        service.get_weather()
    monkeypatch.setattr(service, "monotonic", lambda: delay - 1)
    with pytest.raises(service.ForecastCooldown):
        rain.get_recent_rainfall()
    with pytest.raises(service.ForecastCooldown):
        service.get_weather()
    assert get.call_count == 1
    service.sleep.assert_not_called()
    monkeypatch.setattr(service, "monotonic", lambda: delay)
    assert service.get_weather().current.temperature_2m == 28.2
    assert get.call_count == 2


def test_weather_api(source):
    from fastapi.testclient import TestClient
    from backend.api.main import app

    client = TestClient(app)
    response = client.get("/weather")
    assert response.status_code == 200
    payload = response.json()
    assert payload["current_units"]["precipitation"] == "mm"
    assert payload["current"]["precipitation"] == 0
    assert payload["affects_routing"] is False
    assert client.get("/weather").json() == payload
    assert source[1].call_count == 1


def test_weather_api_unavailable(source):
    from fastapi.testclient import TestClient
    from backend.api.main import app

    source[1].side_effect = http_failure(503)
    response = TestClient(app).get("/weather")
    assert response.status_code == 503
    assert set(response.json()) == {"detail"}
    assert source[1].call_count == 3
    assert service.sleep.call_count == 2
