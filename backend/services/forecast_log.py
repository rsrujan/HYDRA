"""Log failure categories without coordinates, URLs or provider response bodies."""
import json
import logging

import requests

from .weather_service import ForecastCooldown


def log_forecast_error(panel, error):
    cause = error.__cause__ or error
    status = getattr(getattr(cause, "response", None), "status_code", None)
    if isinstance(error, ForecastCooldown):
        reason = "cooldown"
    elif isinstance(cause, requests.HTTPError):
        reason = "provider_http"
    elif isinstance(cause, requests.exceptions.SSLError):
        reason = "tls"
    elif isinstance(cause, requests.Timeout):
        reason = "timeout"
    elif isinstance(cause, requests.ConnectionError):
        reason = "connection"
    elif isinstance(cause, requests.exceptions.JSONDecodeError):
        reason = "invalid_json"
    elif isinstance(cause, (KeyError, TypeError, ValueError, OverflowError)):
        reason = "validation"
    else:
        reason = "unavailable"
    logging.getLogger("uvicorn.error").warning(json.dumps({
        "event": "forecast_failure", "panel": panel, "reason": reason,
        "upstream_status": status if isinstance(status, int) else None,
    }))
