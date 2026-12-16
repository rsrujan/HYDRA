from unittest.mock import Mock

import pytest
import requests

from backend.services import elevation_service as service


class Grid:
    @staticmethod
    def project(x, y):
        return x * 1000, y * 1000

    @staticmethod
    def reverse(x, y):
        return x / 1000, y / 1000


def location(x, y):
    return {"longitude": x, "latitude": y}


def test_samples_follow_bend():
    path = [location(0, 0), location(0.1, 0), location(0.1, 0.2)]
    points = service.sample_route(Grid(), path)
    assert [p["distance_m"] for p in points] == [0, 100, 200, 300]
    assert points[2] == dict(location(0.1, 0.1), distance_m=200)


@pytest.mark.parametrize("length,count", [(10, 2), (1700, 18), (15000, 100)])
def test_endpoints_and_batch_limit(length, count):
    points = service.sample_route(Grid(), [location(0, 0), location(length / 1000, 0)])
    assert len(points) == count
    assert points[0]["distance_m"] == 0
    assert points[-1]["distance_m"] == length


def test_zero_length():
    with pytest.raises(ValueError):
        service.sample_route(Grid(), [location(1, 1)] * 2)


@pytest.fixture
def get(monkeypatch):
    monkeypatch.setattr(service, "sleep", Mock())
    mock = Mock()
    monkeypatch.setattr(service.requests, "get", mock)
    return mock


def test_order_and_signed_change(get):
    get.return_value.json.return_value = {"elevation": [560, 565, 550]}
    points = [location(78, 17), location(79, 18), location(80, 19)]
    result = service.terrain_profile(points)
    get.assert_called_once_with(service.URL, params={
        "latitude": "17,18,19", "longitude": "78,79,80"}, timeout=(5, 15))
    assert result["min_elevation_m"] == 550
    assert result["max_elevation_m"] == 565
    assert result["end_minus_start_m"] == -10
    assert result["samples"][1]["elevation_m"] == 565
    assert "elevation_m" not in points[1]
    assert result["affects_routing"] is False


@pytest.mark.parametrize("values", [[], [1, 2], [None], [True], ["560"], [float("nan")]])
def test_invalid_provider_values(get, values):
    get.return_value.json.return_value = {"elevation": values}
    with pytest.raises(service.ElevationUnavailable):
        service.get_elevations([location(78, 17)])


@pytest.mark.parametrize("points", [[], [location(0, 91)], [location(0, 0)] * 101])
def test_invalid_request(get, points):
    with pytest.raises(ValueError):
        service.get_elevations(points)
    get.assert_not_called()


def test_timeout(get):
    get.side_effect = requests.Timeout()
    with pytest.raises(service.ElevationUnavailable):
        service.get_elevations([location(78, 17)])
    assert get.call_count == 2


def http_error(code):
    response = requests.Response()
    response.status_code = code
    return requests.HTTPError("private URL", response=response)


@pytest.mark.parametrize("code", [400, 403, 429])
def test_no_retry_client_errors(get, code):
    get.return_value.raise_for_status.side_effect = http_error(code)
    with pytest.raises(service.ElevationUnavailable, match=f"HTTP {code}") as error:
        service.get_elevations([location(78, 17)])
    assert "private URL" not in str(error.value)
    assert get.call_count == 1


def test_transient_failure_then_success(get):
    get.return_value.raise_for_status.side_effect = [http_error(503), None]
    get.return_value.json.return_value = {"elevation": [560]}
    assert service.get_elevations([location(78, 17)]) == [560]
    assert get.call_count == 2


def test_tls_diagnostic(get):
    get.side_effect = requests.exceptions.SSLError("private URL")
    with pytest.raises(service.ElevationUnavailable, match="SSLError"):
        service.get_elevations([location(78, 17)])
    assert get.call_count == 1


@pytest.mark.parametrize("body,reason", [
    ({}, "no elevation array"),
    ({"elevation": []}, "Expected 1, received 0"),
    ({"elevation": [None]}, "sample 1"),
])
def test_data_diagnostics(get, body, reason):
    get.return_value.json.return_value = body
    with pytest.raises(service.ElevationUnavailable, match=reason):
        service.get_elevations([location(78, 17)])
    assert get.call_count == 1


def test_invalid_json(get):
    get.return_value.json.side_effect = ValueError("private response")
    with pytest.raises(service.ElevationUnavailable, match="invalid JSON"):
        service.get_elevations([location(78, 17)])
