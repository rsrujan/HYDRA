"""Recent area rainfall estimates for Madhapur. Does not change route costs."""

import json
import math
from copy import deepcopy
from functools import lru_cache
from threading import Lock
from time import monotonic
from datetime import datetime, timedelta, timezone

import requests

from .weather_service import LOCATION, WeatherUnavailable, _request

IST = timezone(timedelta(hours=5, minutes=30))
HOUR = timedelta(hours=1)


def summarize_rainfall(data, now):
    """Report completed IST windows. Missing older data only invalidates affected totals."""
    if now.tzinfo is None:
        raise ValueError("Pass a timezone-aware timestamp.")
    end = now.astimezone(IST).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    hours = [(end - i * HOUR).isoformat(timespec="minutes") for i in range(23, -1, -1)]
    try:
        if data["timezone"] != "Asia/Kolkata" or data["utc_offset_seconds"] != 19800:
            raise ValueError("Wrong time zone")
        units = data["hourly_units"]
        if units["time"] != "iso8601" or units["rain"] != "mm" or units["showers"] != "mm":
            raise ValueError("Unexpected units")
        rows = data["hourly"]
        times, rain, showers = rows["time"], rows["rain"], rows["showers"]
        if not all(isinstance(column, list) for column in (times, rain, showers)):
            raise ValueError("Invalid columns")
        if not len(times) == len(rain) == len(showers):
            raise ValueError("Mismatched columns")

        # Keep one slot per expected timestamp so gaps never shift a slice.
        amounts = []
        for stamp in hours:
            if times.count(stamp) != 1:
                amounts.append(None)
                continue
            i = times.index(stamp)
            pair = (rain[i], showers[i])
            if all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in pair):
                amounts.append(math.fsum(pair))
            else:
                amounts.append(None)

        totals = {}
        averages = {}
        for size in (3, 6, 24):
            window = amounts[-size:]
            if None in window:
                totals[size] = None
                averages[str(size)] = None
                continue

            # Divide the full amount before rounding, including dry hours.
            total_mm = math.fsum(window)
            totals[size] = round(total_mm, 3)
            averages[str(size)] = round(total_mm / size, 3)
        if totals[3] is None:
            raise ValueError("Incomplete three-hour window")
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise WeatherUnavailable("Incomplete or invalid hourly rainfall data.") from exc

    return {
        "source": "Open-Meteo model estimate",
        "requested": LOCATION,
        "timezone": "Asia/Kolkata",
        # Preserve the original three-hour fields for existing callers.
        "start": (end - 3 * HOUR).isoformat(timespec="minutes"),
        "end": end.isoformat(timespec="minutes"),
        "hourly_mm_by_end": dict(zip(hours[-3:], amounts[-3:])),
        "rainfall_3h_mm": totals[3],
        "rainfall_6h_mm": totals[6],
        "rainfall_24h_mm": totals[24],
        "average_intensity_mm_per_hour": averages,
        "window_start_by_hours": {
            str(size): (end - size * HOUR).isoformat(timespec="minutes")
            for size in totals
        },
        "unavailable_hours": [
            stamp for stamp, value in zip(hours, amounts) if value is None
        ],
        "affects_routing": False,
    }


_rain_lock = Lock()


def get_recent_rainfall():
    """Reuse validated data for up to five minutes, bounded by the IST hour."""
    with _rain_lock:
        hour = datetime.now(IST).replace(minute=0, second=0, microsecond=0)
        return deepcopy(_rain_snapshot(int(monotonic() // 300), hour))


@lru_cache(maxsize=1)
def _rain_snapshot(bucket, hour):
    # Include yesterday so the window also works near midnight.
    params = {
        "latitude": LOCATION[0],
        "longitude": LOCATION[1],
        "timezone": "Asia/Kolkata",
        "hourly": "rain,showers",
        "past_days": 1,
        "forecast_days": 1,
    }
    try:
        data = _request(params).json()
    except (requests.RequestException, ValueError) as exc:
        raise WeatherUnavailable("Could not retrieve rainfall from Open-Meteo.") from exc
    return summarize_rainfall(data, datetime.now(IST))


if __name__ == "__main__":
    try:
        print(json.dumps(get_recent_rainfall(), indent=2))
    except WeatherUnavailable as exc:
        raise SystemExit(str(exc)) from exc
