"""Calculate separate offline proximity scores from a segment_features CSV."""
import argparse
import csv
import json
from pathlib import Path

from .environmental_assessment import DECAY_M, number
from .hotspot_proximity import decay
from .route_features import write_csv
from .segment_features import KINDS

FIELDS = ("u", "v", "key", "length_m", "osm_way_ids") + tuple(
    f"distance_to_{kind}_m" for kind in KINDS
)


def score_csv(path):
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Expected the original segment_features CSV header")
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("Wrong column count")
                edge = tuple(int(row[k]) for k in ("u", "v", "key"))
                if edge in seen:
                    raise ValueError("Duplicate directed edge")
                seen.add(edge)
                if not number(row["length_m"]) or not row["osm_way_ids"].strip():
                    raise ValueError("Missing way IDs or invalid length")
                for kind in KINDS:
                    distance = number(row[f"distance_to_{kind}_m"])
                    row[f"{kind}_proximity"] = (
                        None if distance is None else round(decay(distance, DECAY_M), 6)
                    )
            except ValueError as exc:
                raise ValueError(f"Line {reader.line_num} - {exc}") from exc
            rows.append(dict(row, decay_m=DECAY_M, experimental=True, affects_routing=False))
    if not rows:
        raise ValueError("No segment rows")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--segments", required=True, type=Path)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    try:
        rows = score_csv(args.segments)
        if args.csv:
            write_csv(rows, args.csv)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    counts = {k: sum(r[f"{k}_proximity"] is not None for r in rows) for k in KINDS}
    print(json.dumps(dict(directed_segments=len(rows), scored=counts, example=rows[0],
                          experimental=True, affects_routing=False), indent=2))


if __name__ == "__main__":
    main()
