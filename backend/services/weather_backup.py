"""Optional, display-only WeatherAPI.com estimates for the fixed demo area."""
from datetime import datetime, timedelta
import logging
import math
import os
from threading import Lock
from time import monotonic

import requests

from .rainfall_service import IST, HOUR
from .weather_service import LOCATION, UNITS, _pause_seconds

_lock = Lock()
_cache = {}
_pause_until = 0.0
_log = logging.getLogger("uvicorn.error")


def _number(value, minimum=0, maximum=10000):
    if type(value) not in (float, int) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError("Invalid measurement")
    return value


def _load(method, date=None):
    """One process, bounded cache. Never log provider URLs, bodies or credentials."""
    global _pause_until
    key = os.environ.get("WEATHERAPI_KEY", "").strip()
    if not key:
        return None
    with _lock:
        clock = monotonic()
        for slot in list(_cache):
            if _cache[slot][0] <= clock:
                del _cache[slot]
        slot = (method, date)
        if slot in _cache:
            return _cache[slot][1]
        if clock < _pause_until:
            return None
        params = {"key": key, "q": ",".join(map(str, LOCATION))}
        if date:
            params["dt"] = date
        try:
            response = requests.get(
                f"https://api.weatherapi.com/v1/{method}.json",
                params=params, timeout=(2, 3), allow_redirects=False,
            )
            if response.status_code != 200:
                _log.warning("weather_backup http_status=%d", response.status_code)
                if response.status_code in (401, 403, 429):
                    _pause_until = monotonic() + _pause_seconds(response.headers.get("Retry-After"))
                raise ValueError("Provider unavailable")
            payload = response.json()
            loc = payload["location"]
            if loc["tz_id"] not in ("Asia/Kolkata", "Asia/Calcutta"):
                raise ValueError("Wrong timezone")
            lat = _number(loc["lat"], -90, 90)
            lon = _number(loc["lon"], -180, 180)
            if abs(lat - LOCATION[0]) > .25 or abs(lon - LOCATION[1]) > .25:
                raise ValueError("Wrong area")
            if method == "current":
                c = payload["current"]
                result = (lat, lon, datetime.strptime(c["last_updated"], "%Y-%m-%d %H:%M"),
                          _number(c["temp_c"], -100, 70), _number(c["humidity"], 0, 100),
                          _number(c["precip_mm"]))
            else:
                day, = payload["forecast"]["forecastday"]
                if day["date"] != date or not isinstance(day["hour"], list):
                    raise ValueError("Wrong history date")
                result = {}
                for row in day["hour"]:
                    stamp = datetime.strptime(row["time"], "%Y-%m-%d %H:%M")
                    if stamp.date().isoformat() != date or stamp.minute or stamp in result:
                        raise ValueError("Invalid hour")
                    if row.get("precip_mm") is not None:
                        result[stamp] = _number(row["precip_mm"])
                    else:
                        result[stamp] = None
        except (requests.RequestException, ValueError, TypeError, KeyError, OverflowError):
            _log.warning("weather_backup unavailable method=%s", method)
            _cache[slot] = (monotonic() + 60, None)
            return None
        _cache[slot] = (monotonic() + 300, result)
        return result


def current():
    values = _load("current")
    if not values:
        return None
    lat, lon, stamp, temp, humidity, precip = values
    age = datetime.now(IST).replace(tzinfo=None) - stamp
    if not -timedelta(minutes=15) <= age <= HOUR:
        return None
    return {
        "source": "WeatherAPI.com", "fallback": True, "affects_routing": False,
        "requested": LOCATION, "latitude": lat, "longitude": lon, "elevation": None,
        "timezone": "Asia/Kolkata", "current_units": UNITS,
        "current": {"time": stamp.isoformat(timespec="minutes"), "interval": None,
                    "temperature_2m": temp, "relative_humidity_2m": humidity,
                    "precipitation": precip, "rain": None, "showers": None},
    }


def history():
    """Sum precipitation by provider timestamp. No inferred rain or exposure."""
    end = datetime.now(IST).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    stamps = [end - i * HOUR for i in range(24, 0, -1)]
    rows = {}
    for date in sorted({t.date().isoformat() for t in stamps}, reverse=True):
        rows.update(_load("history", date) or {})
    totals = {}
    for size in (3, 6, 24):
        values = [rows.get(t) for t in stamps[-size:]]
        totals[str(size)] = None if None in values else round(math.fsum(values), 3)
    if totals["3"] is None:
        return None
    return {"source": "WeatherAPI.com", "fallback": True, "affects_routing": False,
            "timezone": "Asia/Kolkata", "precipitation_mm": totals,
            "last_hour_label": stamps[-1].isoformat(timespec="minutes")}
