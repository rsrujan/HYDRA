"""Offline audit of historical leads. Never assign a road condition."""
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

DATA = Path(__file__).resolve().parents[2] / "data"
REPORTS = DATA / "history/flood_evidence.csv"
MAP = DATA / "roads/madhapur_roads.osm"
FIELDS = ("report_id event_start_ist event_end_ist article_date_ist area "
          "signal summary publisher url status").split()
SIGNALS = {"area_flooding", "distress_calls", "traffic_disruption"}


def read_reports(path=REPORTS):
    seen = set()
    sources = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected evidence columns")
        for line, row in enumerate(reader, 2):
            if None in row or not all(v and v.strip() == v for v in row.values()):
                raise ValueError(f"Missing, padded or extra field at row {line}")
            if row["status"] != "review_only" or row["signal"] not in SIGNALS:
                raise ValueError(f"Invalid review status or signal at row {line}")
            start, end, article = [date.fromisoformat(row[k]) for k in FIELDS[1:4]]
            if not start <= end <= article:
                raise ValueError(f"Inconsistent dates at row {line}")
            url = urlsplit(row["url"])
            if url.scheme != "https" or not url.hostname:
                raise ValueError(f"Invalid source at row {line}")
            key = (url._replace(fragment="").geturl(), row["area"].casefold())
            if row["report_id"] in seen or key in sources:
                raise ValueError(f"Duplicate report at row {line}")
            seen.add(row["report_id"])
            sources.add(key)
            yield row
    if not seen:
        raise ValueError("Empty evidence file")


def audit(path=REPORTS, osm=MAP):
    rows = list(read_reports(path))
    areas = {r["area"].casefold(): r["area"] for r in rows}
    tags = {area: set() for area in areas.values()}
    for _, element in ElementTree.iterparse(osm):
        if element.tag == "tag":
            area = areas.get(element.get("v", "").casefold())
            key = element.get("k", "")
            if area and (key == "name" or key.startswith("addr:")):
                tags[area].add(key)
        element.clear()
    return {
        "review_only_reports": len(rows),
        "signals": dict(Counter(r["signal"] for r in rows)),
        "osm_text_matches": {a: sorted(keys) for a, keys in tags.items()},
        "labels_created": 0,
        "affects_routing": False,
        "note": "Place names do not identify a flooded or dry road.",
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
