"""Recent area rainfall estimates for Madhapur. Does not change route costs."""

import json
import math
from datetime import datetime, timedelta, timezone

import requests

from .weather_service import LOCATION, WeatherUnavailable, _request

IST = timezone(timedelta(hours=5, minutes=30))
HOUR = timedelta(hours=1)


def summarize_rainfall(data, now):
    """Use only the three consecutive hourly intervals ending at or before now."""
    if now.tzinfo is None:
        raise ValueError("Pass a timezone-aware timestamp.")
    end = now.astimezone(IST).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    hours = [(end - i * HOUR).isoformat(timespec="minutes") for i in (2, 1, 0)]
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

        amounts = []
        for stamp in hours:
            if times.count(stamp) != 1:
                raise ValueError("Missing or duplicated hour")
            i = times.index(stamp)
            for value in (rain[i], showers[i]):
                if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                    raise ValueError("Invalid rainfall")
            amounts.append(math.fsum([rain[i], showers[i]]))
        total = math.fsum(amounts)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise WeatherUnavailable("Incomplete or invalid hourly rainfall data.") from exc

    return {
        "source": "Open-Meteo model estimate",
        "requested": LOCATION,
        "timezone": "Asia/Kolkata",
        "start": (end - 3 * HOUR).isoformat(timespec="minutes"),
        "end": end.isoformat(timespec="minutes"),
        "hourly_mm_by_end": dict(zip(hours, amounts)),
        "rainfall_3h_mm": round(total, 3),
        "affects_routing": False,
    }


def get_recent_rainfall():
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
