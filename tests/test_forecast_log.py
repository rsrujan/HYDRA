import json
from unittest.mock import patch

import pytest
import requests

from backend.services.forecast_log import log_forecast_error


@pytest.mark.parametrize("cause, reason", [
    (requests.HTTPError("private"), "provider_http"),
    (requests.Timeout("private"), "timeout"),
    (requests.exceptions.SSLError("private"), "tls"),
    (requests.ConnectionError("private"), "connection"),
    (requests.exceptions.JSONDecodeError("private", "", 0), "invalid_json"),
    (ValueError("private"), "validation"),
    (RuntimeError("private"), "unavailable"),
])
def test_forecast_error(cause, reason):
    if isinstance(cause, requests.HTTPError):
        cause.response = requests.Response()
        cause.response.status_code = 429
    error = RuntimeError("private")
    error.__cause__ = cause
    with patch("backend.services.forecast_log.logging.getLogger") as logger:
        log_forecast_error("weather", error)
    message = logger.return_value.warning.call_args.args[0]
    assert "private" not in message
    assert json.loads(message) == {
        "event": "forecast_failure", "panel": "weather", "reason": reason,
        "upstream_status": 429 if reason == "provider_http" else None,
    }
