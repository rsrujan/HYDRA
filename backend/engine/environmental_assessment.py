"""Offline exploratory assessment. No flood labels, predictions or routing effects."""
import argparse
import csv
import json
import math
from pathlib import Path

from . import hotspot_proximity as hp
from . import route_features as rf

WEIGHTS = {"rainfall": 0.4, "terrain": 0.3, "water": 0.2, "hotspot": 0.1}
DEPTH_REFERENCE_M = 3.0
DECAY_M = 200.0


def weighted_score(rainfall, terrain, water, hotspot):
    values = dict(rainfall=rainfall, terrain=terrain, water=water, hotspot=hotspot)
    terms = {}
    for name, value in values.items():
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"Invalid normalized {name}")
        terms[name] = WEIGHTS[name] * value
    weight = math.fsum(WEIGHTS[name] for name in terms)
    total = math.fsum(terms.values())
    return dict(available_weight=round(weight, 6), weighted_sum=round(total, 8),
                missing="|".join(name for name in values if name not in terms),
                experimental_score=round(total / weight, 6) if weight else None)


def number(value):
    if value is None or value == "":
        return None
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError("Expected a finite nonnegative measurement")
    return result


def assess(rows, points):
    proximity = hp.calculate(rows, points, scale=DECAY_M)
    output = []
    for row, site in zip(rows, proximity, strict=True):
        depth = number(row["relative_depth_m"])
        distance = number(row["distance_to_water_m"])
        values = dict(
            rainfall=number(row["experimental_exposure"]),
            terrain=None if depth is None else min(depth / DEPTH_REFERENCE_M, 1.0),
            water=None if distance is None else round(hp.decay(distance, DECAY_M), 6),
            hotspot=site["experimental_proximity"],
        )
        result = weighted_score(**values)
        output.append(dict(**site, rain_end_ist=row["rain_end_ist"],
                           relative_depth_m=depth, distance_to_water_m=distance,
                           **values, **result))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--features", type=Path)
    parser.add_argument("--reviews", type=Path, default=hp.REVIEWS)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    try:
        rows = rf.snapshot(True) if args.demo else hp.samples(args.features)
        points = hp.reviewed(args.reviews)
        results = assess(rows, points)
        if args.csv:
            rf.write_csv(results, args.csv)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(row_count=len(results), verified_sites=len(points),
                          missing_counts={k: sum(r[k] is None for r in results) for k in WEIGHTS},
                          weights=WEIGHTS, affects_routing=False, experimental=True,
                          example=results[min(3, len(results)-1)]), indent=2))


if __name__ == "__main__":
    main()
