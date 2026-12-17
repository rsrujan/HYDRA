"""Experimental distance to reviewed historical sites, separate from routing."""
import argparse
import csv
import json
import math
from pathlib import Path

from .ghmc_sites import SITES, read_sites
from .validate_features import validate
from .water_proximity import PROJECT

REVIEWS = SITES.with_name("hotspot_reviews.csv")
FIELDS = "serial status latitude longitude evidence_ref reviewer".split()


def decay(distance, scale=200.0):
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("Decay scale must be finite and positive")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError("Invalid distance")
    return math.exp(-distance / scale)


def project(row):
    lat, lon = float(row["latitude"]), float(row["longitude"])
    if not (17.435 <= lat <= 17.462 and 78.377 <= lon <= 78.406):
        raise ValueError("Point outside Madhapur coverage")
    return PROJECT(lon, lat)


def reviewed(path=REVIEWS):
    remaining = {s["serial"] for s in read_sites(SITES)}
    points = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError("Expected a hotspot review register")
        for row in reader:
            if None in row or any(v is None or v != v.strip() for v in row.values()):
                raise ValueError("Malformed review row")
            serial = row["serial"]
            if serial not in remaining:
                raise ValueError("Unknown or duplicate serial")
            remaining.remove(serial)
            if row["status"] in ("pending", "rejected"):
                continue
            if row["status"] != "verified" or not row["reviewer"] or not row["evidence_ref"]:
                raise ValueError(f"Invalid review or missing evidence for {serial}")
            points[serial] = project(row)
    if remaining:
        raise ValueError("Incomplete review register")
    return points


def samples(path):
    if path is None:
        data = json.loads(Path(__file__).with_name("feature_demo.json").read_text(encoding="utf-8"))
        return [dict(r, sample_index=i, mode="demo", route_type="shortest")
                for i, r in enumerate(data["samples"])]
    report = validate(path)
    if not report["valid"]:
        raise ValueError(str(report["errors"][:3]))
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def calculate(rows, points, scale=200.0, *, demo=False):
    decay(0, scale)
    if demo and points:
        raise ValueError("Cannot combine synthetic and reviewed sites")
    if demo:
        # One artificial site exactly 200 grid metres east of the first point.
        x, y = project(rows[0])
        points = {"DEMO": (x + 200, y)}
    output = []
    for row in rows:
        p = project(row)
        nearest = min(((math.dist(p, xy), key) for key, xy in points.items()), default=None)
        distance, site, score = None, None, None
        if nearest is not None:
            d, site = nearest
            distance, score = round(d, 2), round(decay(d, scale), 6)
        item = {k: row[k] for k in ("mode", "route_type", "sample_index", "distance_m",
                                    "latitude", "longitude")}
        item.update(site_mode="synthetic" if demo else "reviewed",
                    site_count=len(points), nearest_site=site, distance_to_site_m=distance,
                    decay_m=scale, experimental_proximity=score, affects_routing=False)
        output.append(item)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--demo", action="store_true")
    group.add_argument("--reviews", type=Path, default=REVIEWS)
    parser.add_argument("--features", type=Path)
    parser.add_argument("--decay-m", type=float, default=200.0)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    if args.demo and args.features:
        parser.error("Synthetic mode uses only the bundled route")
    try:
        points = {} if args.demo else reviewed(args.reviews)
        result = calculate(samples(args.features), points, args.decay_m, demo=args.demo)
        if args.csv:
            with args.csv.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(result[0]))
                writer.writeheader()
                writer.writerows(result)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(row_count=len(result), verified_sites_used=len(points),
                          scored_samples=sum(r["nearest_site"] is not None for r in result),
                          synthetic=args.demo, affects_routing=False, example=result[0]), indent=2))


if __name__ == "__main__":
    main()
