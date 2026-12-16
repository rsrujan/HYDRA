"""Explore terrain along HYDRA's default route. Never used for routing.

Source and attribution: https://open-meteo.com/en/docs/elevation-api
Copernicus DEM GLO-90 via Open-Meteo. Terrain estimates are not road surveys.
"""

import argparse
import json
import math
from time import sleep

import requests
from shapely.geometry import LineString

URL = "https://api.open-meteo.com/v1/elevation"


class ElevationUnavailable(RuntimeError):
    """A complete profile could not be obtained."""


def sample_route(router, coordinates):
    """Interpolate along projected route geometry, including both endpoints."""
    if len(coordinates) < 2:
        raise ValueError("A route requires two or more points.")
    line = LineString([router.project(p["longitude"], p["latitude"]) for p in coordinates])
    if not math.isfinite(line.length) or line.length <= 0:
        raise ValueError("Invalid route length.")
    # Equal intervals avoid a very short final segment. Limit to one API request.
    intervals = min(99, max(1, round(line.length / 100)))
    samples = []
    for i in range(intervals + 1):
        distance = line.length * i / intervals
        point = line.interpolate(distance)
        lon, lat = router.reverse(point.x, point.y)
        samples.append({"distance_m": round(distance, 2), "latitude": round(lat, 6),
                        "longitude": round(lon, 6)})
    return samples


def _fetch(params):
    """Retry transient failures once. Keep coordinates and response bodies private."""
    for attempt in range(2):
        try:
            response = requests.get(URL, params=params, timeout=(5, 15))
            response.raise_for_status()
            return response
        except requests.HTTPError as exc:
            code = exc.response.status_code if exc.response is not None else "unknown"
            if attempt or code not in (500, 502, 503, 504):
                hint = " Wait before retrying." if code == 429 else ""
                raise ElevationUnavailable(f"Elevation API returned HTTP {code}.{hint}") from exc
        except (requests.exceptions.SSLError, requests.exceptions.ProxyError) as exc:
            raise ElevationUnavailable(f"Elevation connection failed ({type(exc).__name__}).") from exc
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt:
                raise ElevationUnavailable(
                    f"Elevation request failed twice ({type(exc).__name__})."
                ) from exc
        except requests.RequestException as exc:
            raise ElevationUnavailable(f"Elevation request failed ({type(exc).__name__}).") from exc
        sleep(1)


def get_elevations(samples):
    """Fetch one ordered batch. A missing measurement invalidates this profile."""
    if not 1 <= len(samples) <= 100:
        raise ValueError("Expected 1 to 100 samples.")
    params = {}
    for key, limit in (("latitude", 90), ("longitude", 180)):
        values = [p.get(key) for p in samples]
        if any(type(v) not in (int, float) or not -limit <= v <= limit for v in values):
            raise ValueError(f"Invalid {key}.")
        params[key] = ",".join(map(str, values))
    response = _fetch(params)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ElevationUnavailable("Elevation API returned invalid JSON.") from exc
    heights = payload.get("elevation") if isinstance(payload, dict) else None
    if not isinstance(heights, list):
        raise ElevationUnavailable("Elevation API response has no elevation array.")
    if len(heights) != len(samples):
        raise ElevationUnavailable(f"Elevation count mismatch. Expected {len(samples)}, received {len(heights)}.")
    for index, height in enumerate(heights, start=1):
        if type(height) not in (float, int) or (isinstance(height, float) and not math.isfinite(height)):
            raise ElevationUnavailable(f"Invalid or missing elevation at sample {index}.")
    return heights


def terrain_profile(samples):
    heights = get_elevations(samples)
    points = [dict(point, elevation_m=h) for point, h in zip(samples, heights, strict=True)]
    return {
        "source": "Copernicus DEM GLO-90 via Open-Meteo",
        "resolution_m": 90,
        "affects_routing": False,
        "sample_count": len(points),
        "min_elevation_m": min(heights),
        "max_elevation_m": max(heights),
        "end_minus_start_m": round(heights[-1] - heights[0], 2),
        "samples": points,
    }


if __name__ == "__main__":
    from backend.engine.flood_risk_engine import DESTINATION, START, Router, load_graph

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Preview sample locations only")
    args = parser.parse_args()
    router = Router(load_graph())
    route = router.compare(START, DESTINATION, [])["shortest_route"]
    samples = sample_route(router, route["coordinates"])
    if args.offline:
        result = {"sample_count": len(samples), "first": samples[0], "last": samples[-1]}
    else:
        try:
            result = terrain_profile(samples)
        except ElevationUnavailable as exc:
            raise SystemExit(str(exc)) from exc
    print(json.dumps(result, indent=2))
