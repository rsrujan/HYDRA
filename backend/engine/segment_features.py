"""Offline geographic measurements for directed road edges. No routing changes."""
import argparse
import csv
import json
from math import isfinite
from pathlib import Path

from shapely import STRtree, transform
from shapely.geometry import Point, shape

from . import hotspot_proximity as sites
from . import water_proximity as water
from .flood_risk_engine import Router, load_graph, values

KINDS = ("water", "wetland", "stream", "hotspot")


def build_indexes(collection, reviewed):
    layers = {kind: [] for kind in KINDS}
    for item in collection["features"]:
        kind = item["properties"]["kind"]
        if kind not in KINDS[:3]:
            raise ValueError("Unexpected mapped feature type")
        geom = transform(shape(item["geometry"]), water.PROJECT, interleaved=False)
        layers[kind].append(geom)
    layers["hotspot"] = [Point(xy) for xy in reviewed.values()]
    for geometries in layers.values():
        if any(g.is_empty or not g.is_valid for g in geometries):
            raise ValueError("Invalid mapped geometry")
    return {kind: STRtree(geometries) for kind, geometries in layers.items()}


def gap(line, tree):
    if len(tree) == 0:
        return None
    distance = line.distance(tree.geometries[tree.nearest(line)])
    if not isfinite(distance) or distance < 0:
        raise ValueError("Invalid distance")
    return round(distance, 3)


def extract(router, indexes):
    if router.g.graph["crs"].to_epsg() != 32644:
        raise ValueError("Expected UTM zone 44N")
    for u, v, key, edge in router.g.edges(keys=True, data=True):
        line = router.lines[edge["idx"]]
        length = float(edge["length"])
        if not isfinite(length) or length <= 0 or line.is_empty or not line.is_valid:
            raise ValueError(f"Invalid road {u}/{v}/{key}")
        row = dict(u=u, v=v, key=key, length_m=length,
                   osm_way_ids="|".join(sorted(map(str, values(edge["osmid"])))))
        for kind in KINDS:
            row[f"distance_to_{kind}_m"] = gap(line, indexes[kind])
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--reviews", type=Path, default=sites.REVIEWS)
    args = parser.parse_args()
    try:
        router = Router(load_graph())
        indexes = build_indexes(water.extract_water(), sites.reviewed(args.reviews))
        rows = list(extract(router, indexes))
        if not rows:
            raise ValueError("No road segments")
        if args.csv:
            with args.csv.open("x", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    except (ValueError, csv.Error, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(directed_segments=len(rows), affects_routing=False,
                          source=water.SOURCE, example=rows[0],
                          features={k: len(indexes[k]) for k in KINDS},
                          missing={k: sum(r[f"distance_to_{k}_m"] is None for r in rows)
                                   for k in KINDS}), indent=2))


if __name__ == "__main__":
    main()
