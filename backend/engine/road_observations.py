"""Audit road evidence offline. Labels reflect human review only."""
import argparse
import csv
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shapely.geometry import Point

from .flood_risk_engine import BASE_DIR, Router, load_graph

DEFAULT = BASE_DIR / "data/history/road_observations.csv"
FIELDS = ("id road observed_ist latitude longitude condition source_type "
          "evidence_ref review reviewer").split()
IST = timezone(timedelta(hours=5, minutes=30))


def road_index(router):
    result = {}
    for u, v, key, edge in router.g.edges(keys=True, data=True):
        names = edge.get("name", [])
        for name in names if isinstance(names, list) else [names]:
            result.setdefault(name.casefold(), {})[(u, v, key)] = router.lines[edge["idx"]]
    return result


def assess(row, router, roads):
    if row["condition"] not in {"dry", "flooded", "unknown"}:
        raise ValueError("Invalid condition")
    if row["review"] not in {"pending", "verified", "rejected"}:
        raise ValueError("Invalid review")
    if row["source_type"] not in {"press", "field", "official", "camera"}:
        raise ValueError("Invalid source type")
    matches = roads.get(row["road"].casefold(), {})
    result = dict(id=row["id"], candidates=len(matches), flood_label=None,
                  status=row["review"])
    if row["review"] != "verified":
        return result
    if not row["reviewer"] or row["source_type"] == "press" or row["condition"] == "unknown":
        raise ValueError("Verification requires reviewer and direct evidence of road condition")
    stamp = row["observed_ist"]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\+05:30", stamp):
        raise ValueError("Expected YYYY-MM-DDTHH:MM+05:30")
    if datetime.fromisoformat(stamp) > datetime.now(IST):
        raise ValueError("Future observation")
    lat, lon = float(row["latitude"]), float(row["longitude"])
    if not (17.435 <= lat <= 17.462 and 78.377 <= lon <= 78.406):
        raise ValueError("Outside Madhapur coverage")
    point = Point(*router.project(lon, lat))
    nearby = [edge for edge, line in matches.items() if line.distance(point) <= 15]
    if len(nearby) != 1:
        raise ValueError("Require one matching directed road within 15 metres")
    result.update(edge=list(nearby[0]), observed_ist=stamp, latitude=lat, longitude=lon,
                  flood_label=int(row["condition"] == "flooded"))
    return result


def audit(path=DEFAULT, router=None):
    if router is None:
        router = Router(load_graph())
    roads = road_index(router)
    ids, keys, results = set(), set(), []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected observation columns")
        for number, row in enumerate(reader, 2):
            if None in row or any(v is None or v != v.strip() for v in row.values()):
                raise ValueError(f"Malformed row {number}")
            if not all(row[k] for k in ("id", "road", "evidence_ref")) or row["id"] in ids:
                raise ValueError(f"Missing identity or duplicate ID on row {number}")
            ids.add(row["id"])
            try:
                item = assess(row, router, roads)
            except ValueError as exc:
                raise ValueError(f"Row {number}: {exc}") from exc
            if item["flood_label"] is not None:
                key = (tuple(item["edge"]), item["observed_ist"])
                if key in keys:
                    raise ValueError(f"Duplicate or conflicting road and minute on row {number}")
                keys.add(key)
            results.append(item)
    if not results:
        raise ValueError("Empty register")
    return dict(observations=results, labelled_rows=len(keys), affects_routing=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=DEFAULT)
    try:
        print(json.dumps(audit(parser.parse_args().path), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
