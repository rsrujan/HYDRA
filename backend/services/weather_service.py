"""Read modelled weather for Madhapur from Open-Meteo (https://open-meteo.com/)."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from time import monotonic, sleep

import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError

URL = "https://api.open-meteo.com/v1/forecast"
LOCATION = (17.4483, 78.3915)
UNITS = {
    "time": "iso8601",
    "interval": "seconds",
    "temperature_2m": "°C",
    "relative_humidity_2m": "%",
    "precipitation": "mm",
    "rain": "mm",
    "showers": "mm",
}


class WeatherUnavailable(RuntimeError):
    """Unknown weather must never be interpreted as zero rain."""


class Values(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, frozen=True, strict=True)
    temperature_2m: float
    relative_humidity_2m: float = Field(ge=0, le=100)
    precipitation: float = Field(ge=0)
    rain: float = Field(ge=0)
    showers: float = Field(ge=0)
    interval: int = Field(gt=0)
    time: str


class Weather(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, frozen=True, strict=True)
    requested: tuple[float, float] = LOCATION
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation: float
    current: Values


def _request(params):
    """Retry only transient failures, with at most three attempts."""
    for attempt in range(3):
        delay = 2**attempt
        try:
            response = requests.get(URL, params=params, timeout=(2, 3))
            response.raise_for_status()
            return response
        except requests.exceptions.SSLError:
            raise
        except requests.HTTPError as exc:
            failed = exc.response
            if failed is None or failed.status_code not in {429, 500, 502, 503, 504}:
                raise
            retry_after = failed.headers.get("Retry-After")
            if retry_after is not None:
                # Never retry earlier than requested. Defer long or date-based waits.
                if (
                    not retry_after.isdecimal()
                    or len(retry_after) > 2
                    or int(retry_after) > 3
                ):
                    raise
                delay = max(delay, int(retry_after))
            if attempt == 2:
                raise
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 2:
                raise
        sleep(delay)


@lru_cache(maxsize=1)
def _fetch(window: int) -> Weather:
    """Cache successful responses for one five-minute time bucket."""
    params = dict(
        latitude=LOCATION[0],
        longitude=LOCATION[1],
        current="temperature_2m,relative_humidity_2m,precipitation,rain,showers",
        timezone="Asia/Kolkata",
    )
    try:
        response = _request(params)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise WeatherUnavailable(
            "Open-Meteo request failed or returned invalid JSON."
        ) from exc

    try:
        units = data["current_units"]
        if any(units[key] != expected for key, expected in UNITS.items()):
            raise ValueError("Unexpected units")
        if data["utc_offset_seconds"] != 19800 or data["timezone"] != "Asia/Kolkata":
            raise ValueError("Unexpected time zone")
        result = Weather.model_validate({**data, "requested": LOCATION})
        stamp = datetime.fromisoformat(result.current.time)
        if stamp.tzinfo is not None:
            raise ValueError("Expected local time")
        return result
    except (KeyError, TypeError, ValidationError, ValueError) as exc:
        raise WeatherUnavailable("Invalid weather fields, units or timestamp.") from exc


def get_weather() -> Weather:
    """Return a recent model estimate, with time expressed in India Standard Time."""
    result = _fetch(int(monotonic() // 300))
    ist = timezone(timedelta(hours=5, minutes=30))
    age = datetime.now(ist).replace(tzinfo=None) - datetime.fromisoformat(
        result.current.time
    )
    if not -timedelta(minutes=15) <= age <= timedelta(minutes=60):
        _fetch.cache_clear()
        raise WeatherUnavailable(
            "Weather timestamp is outside the accepted time window."
        )
    return result


if __name__ == "__main__":
    try:
        print(get_weather().model_dump_json(indent=2))
    except WeatherUnavailable as exc:
        raise SystemExit(str(exc)) from exc
