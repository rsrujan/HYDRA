"""Estimate signed terrain grades between consecutive route samples."""

import argparse
import json
import math
from itertools import pairwise


def calculate_slopes(samples):
    """Use cumulative horizontal distances in metres, in travel order."""
    if len(samples) < 2:
        raise ValueError("At least two samples are required.")
    points = []
    for i, sample in enumerate(samples, 1):
        distance = sample.get("distance_m")
        height = sample.get("elevation_m")
        if any(type(v) not in (int, float) or not math.isfinite(v)
               for v in (distance, height)):
            raise ValueError(f"Invalid distance or elevation at sample {i}.")
        if distance < 0 or (points and distance <= points[-1][0]):
            raise ValueError("Distances must be nonnegative and strictly increasing.")
        points.append((distance, height))

    segments = []
    changes = []
    for (start, h1), (end, h2) in pairwise(points):
        rise = h2 - h1
        grade = 100 * rise / (end - start)
        if not math.isfinite(grade):
            raise ValueError("Slope outside numeric range.")
        changes.append(rise)
        segments.append({
            "start_m": start, "end_m": end,
            "change_m": round(rise, 3),
            "slope_percent": round(grade, 3),
        })

    # Net grade weights each interval by distance, including level intervals.
    length = points[-1][0] - points[0][0]
    net = points[-1][1] - points[0][1]
    return {
        "affects_routing": False,
        "segment_count": len(segments),
        "distance_m": round(length, 3),
        "ascent_m": round(math.fsum(v for v in changes if v > 0), 3),
        "descent_m": round(math.fsum(-v for v in changes if v < 0), 3),
        "net_change_m": round(net, 3),
        "net_grade_percent": round(100 * net / length, 3),
        "min_grade_percent": min(s["slope_percent"] for s in segments),
        "max_grade_percent": max(s["slope_percent"] for s in segments),
        "segments": segments,
    }


def demo_samples():
    """Recorded Madhapur profile from Copernicus DEM GLO-90 via Open-Meteo."""
    distances = [0, 99.63, 199.27, 298.90, 398.54, 498.17, 597.80, 697.44, 797.07,
                 896.71, 996.34, 1095.98, 1195.61, 1295.24, 1394.88, 1494.51, 1594.15, 1693.78]
    heights = [578, 577, 575, 571, 573, 568, 565, 567, 564,
               565, 567, 566, 565, 562, 562, 568, 573, 573]
    return [{"distance_m": d, "elevation_m": h}
            for d, h in zip(distances, heights, strict=True)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Replay the recorded profile offline")
    parser.add_argument("--low-points", action="store_true",
                        help="Show local minima along the profile instead of segment grades")
    args = parser.parse_args()
    if args.demo:
        samples = demo_samples()
    else:
        from backend.engine.flood_risk_engine import START, DESTINATION, Router, load_graph
        from backend.services.elevation_service import ElevationUnavailable, sample_route, terrain_profile

        router = Router(load_graph())
        route = router.compare(START, DESTINATION, [])["shortest_route"]
        try:
            samples = terrain_profile(sample_route(router, route["coordinates"]))["samples"]
        except ElevationUnavailable as exc:
            raise SystemExit(str(exc)) from exc
    if args.low_points:
        from backend.engine.low_points import find_low_points

        try:
            result = find_low_points(samples)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    else:
        result = calculate_slopes(samples)
    print(json.dumps({"demo": args.demo, "source": "Copernicus DEM GLO-90 via Open-Meteo",
                      "resolution_m": 90, **result}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
