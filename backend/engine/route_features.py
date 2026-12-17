"""Export unlabelled point features for the Madhapur shortest route."""

import argparse
import csv
import json
from math import isfinite
from pathlib import Path

from shapely import transform
from shapely.geometry import Point, shape

from backend.engine import water_proximity as water
from backend.engine.low_points import find_low_points
from backend.engine.rainfall_exposure import WINDOWS, calculate_exposure
from backend.engine.terrain_slope import calculate_slopes
from backend.services import elevation_service, rainfall_service
from backend.services.weather_service import LOCATION, WeatherUnavailable


def build_rows(samples, rain, collection, *, mode):
    """Keep point measurements separate from the shared area rainfall estimate."""
    grades = calculate_slopes(samples)["segments"]
    lows = find_low_points(samples)["candidates"] if len(samples) >= 3 else []
    exposure = calculate_exposure(rain)
    area = dict(rain_end_ist=rain["end"], rain_area_lat=rain["requested"][0],
                rain_area_lon=rain["requested"][1])
    for hours in WINDOWS:
        key = f"rainfall_{hours}h_mm"
        area[key] = rain[key]
        area[f"intensity_{hours}h_mm_per_hour"] = rain["average_intensity_mm_per_hour"][str(hours)]
    area["experimental_exposure"] = exposure["exposure_score"]

    # Project once per geometry. Route-wide minima cannot describe individual points.
    layers = {"water": [], "wetland": [], "stream": []}
    for feature in collection["features"]:
        geom = transform(shape(feature["geometry"]), water.PROJECT, interleaved=False)
        if geom.is_empty or not geom.is_valid:
            raise ValueError("Invalid mapped water feature.")
        layers[feature["properties"]["kind"]].append(geom)

    rows = []
    for i, sample in enumerate(samples):
        lon, lat = sample["longitude"], sample["latitude"]
        if any(type(v) not in (int, float) or not isfinite(v) for v in (lon, lat)):
            raise ValueError("Invalid sample coordinates.")
        if not (78 <= lon <= 79 and 17 <= lat <= 18):
            raise ValueError("Expected a Hyderabad route.")
        point = Point(*water.PROJECT(lon, lat))
        d = sample["distance_m"]
        h = sample["elevation_m"]
        # A flat run touching either endpoint has no two-sided comparison.
        if i == 0 or samples[i-1]["elevation_m"] != h:
            last = i
            while last + 1 < len(samples) and samples[last+1]["elevation_m"] == h:
                last += 1
            bounded = i > 0 and last < len(samples) - 1
        low = next((n for n, c in enumerate(lows, 1) if c["start_m"] <= d <= c["end_m"]), None)
        depth = lows[low-1]["relative_depth_m"] if low else (0 if bounded else None)
        row = dict(mode=mode, route_type="shortest", sample_index=i, distance_m=d,
                   latitude=lat, longitude=lon, elevation_m=h,
                   incoming_grade_pct=grades[i-1]["slope_percent"] if i else None,
                   is_low_point=int(low is not None) if bounded else None,
                   low_point_id=low, relative_depth_m=depth)
        for kind, geometries in layers.items():
            row[f"distance_to_{kind}_m"] = (round(min(point.distance(g) for g in geometries), 2)
                                            if geometries else None)
        row.update(area, flood_label=None)
        rows.append(row)
    return rows


def snapshot(demo):
    if demo:
        samples = json.loads(Path(__file__).with_name("feature_demo.json").read_text())["samples"]
        # Replay the recorded dry area estimate from the 16 December demo.
        rain = dict(end="2026-12-16T22:00", requested=LOCATION,
                    rainfall_3h_mm=0, rainfall_6h_mm=0, rainfall_24h_mm=0,
                    average_intensity_mm_per_hour={"3": 0, "6": 0, "24": 0})
    else:
        from backend.engine.flood_risk_engine import START, DESTINATION, Router, load_graph
        router = Router(load_graph())
        route = router.compare(START, DESTINATION, [])["shortest_route"]
        points = elevation_service.sample_route(router, route["coordinates"])
        samples = elevation_service.terrain_profile(points)["samples"]
        rain = rainfall_service.get_recent_rainfall()
    return build_rows(samples, rain, water.extract_water(), mode="demo" if demo else "live")


def write_csv(rows, path):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Replay recorded samples offline")
    parser.add_argument("--csv", type=Path, help="Create a new CSV without overwriting an existing file")
    args = parser.parse_args()
    try:
        rows = snapshot(args.demo)
        if args.csv:
            write_csv(rows, args.csv)
    except (WeatherUnavailable, elevation_service.ElevationUnavailable, OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(
        row_count=len(rows), low_sections=len({r["low_point_id"] for r in rows if r["low_point_id"]}),
        low_samples=sum(r["is_low_point"] == 1 for r in rows), labelled_rows=0,
        affects_routing=False, source=water.SOURCE, terrain="Copernicus GLO-90 via Open-Meteo",
        rainfall="Open-Meteo area estimate", csv=str(args.csv) if args.csv else None,
        example=next((r for r in rows if r["is_low_point"]), rows[0])
    ), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
