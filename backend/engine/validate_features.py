"""Read-only quality checks for one HYDRA shortest-route CSV snapshot."""

import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from math import dist, isclose, isfinite
from xml.etree.ElementTree import ParseError
from pathlib import Path

from backend.engine import route_features as rf
from backend.engine.rainfall_exposure import WINDOWS, calculate_exposure

FIELDS = """mode route_type sample_index distance_m latitude longitude elevation_m
incoming_grade_pct is_low_point low_point_id relative_depth_m distance_to_water_m
distance_to_wetland_m distance_to_stream_m rain_end_ist rain_area_lat rain_area_lon
rainfall_3h_mm intensity_3h_mm_per_hour rainfall_6h_mm intensity_6h_mm_per_hour
rainfall_24h_mm intensity_24h_mm_per_hour experimental_exposure flood_label""".split()
TEXT = {"mode", "route_type", "rain_end_ist", "flood_label"}
AREA = FIELDS[14:-1]
SHARED = ["mode", "route_type", *AREA]


def check_rain(row):
    stamp = datetime.strptime(row["rain_end_ist"], "%Y-%m-%dT%H:%M")
    if stamp.minute or stamp.isoformat(timespec="minutes") != row["rain_end_ist"]:
        raise ValueError("rain_end_ist must be a completed hour in YYYY-MM-DDTHH:00 format")
    if (row["rain_area_lat"], row["rain_area_lon"]) != tuple(rf.LOCATION):
        raise ValueError("unexpected rainfall location")
    if row["rainfall_3h_mm"] is None:
        raise ValueError("missing required 3-hour rainfall")
    missing = False
    for hours in WINDOWS:
        total = row[f"rainfall_{hours}h_mm"]
        rate = row[f"intensity_{hours}h_mm_per_hour"]
        if total is None:
            missing = True
            if rate is not None:
                raise ValueError(f"{hours}h intensity without rainfall")
        elif missing:
            raise ValueError("longer rainfall window available despite missing shorter window")
        # Totals and intensities are rounded independently to three decimals.
        elif rate is None or rate < 0 or abs(total / hours - rate) > 0.000501 * (1 + 1/hours):
            raise ValueError(f"inconsistent {hours}h intensity")
    expected = calculate_exposure(row)["exposure_score"]
    score = row["experimental_exposure"]
    if expected is None:
        if score is not None:
            raise ValueError("exposure requires all rainfall windows")
    elif score is None or not 0 <= score <= 1 or not isclose(score, expected, abs_tol=1e-8):
        raise ValueError("inconsistent experimental_exposure")


def validate(path):
    errors, warnings, rows = [], [], []
    labels, blanks, seen = Counter(), Counter(), set()
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(FIELDS) or set(fields) != set(FIELDS):
            raise ValueError("Expected the 25 unique HYDRA columns. Missing: "
                             + str(sorted(set(FIELDS)-set(fields))) + " Extra: "
                             + str(sorted(set(fields)-set(FIELDS))))
        for i, row in enumerate(reader):
            if i >= 100:
                raise ValueError("More than 100 samples. Validate one route export at a time.")
            if None in row or None in row.values():
                raise ValueError(f"Line {reader.line_num}: wrong number of cells")
            where = f"Line {reader.line_num}: "
            blanks.update(k for k in FIELDS if row[k] == "")
            label = row["flood_label"]
            if label not in ("", "0", "1"):
                errors.append(where + "flood_label must be blank, 0 or 1")
            else:
                labels[label] += 1
            if row["mode"] == "demo" and label:
                errors.append(where + "demo rows must stay unlabelled")
            if row["mode"] not in ("demo", "live") or row["route_type"] != "shortest":
                errors.append(where + "unexpected mode or route_type")
            for key in FIELDS:
                if key in TEXT:
                    continue
                try:
                    value = None if row[key] == "" else float(row[key])
                    if value is not None and not isfinite(value):
                        raise ValueError
                    row[key] = value
                except ValueError:
                    errors.append(where + f"{key} must be finite and numeric")
                    row[key] = None
            if row["sample_index"] in seen:
                errors.append(where + "duplicate sample_index")
            seen.add(row["sample_index"])
            if row["sample_index"] != i:
                errors.append(where + f"expected sample_index {i}")
            if rows and any(row[k] != rows[0][k] for k in SHARED):
                errors.append(where + "mixed route or rainfall snapshot")
            if i == 0 and row["distance_m"] != 0:
                errors.append(where + "route must start at zero metres")
            for key in ("distance_m", "latitude", "longitude", "elevation_m"):
                if row[key] is None:
                    errors.append(where + "missing " + key)
            if row["elevation_m"] is not None and not -500 <= row["elevation_m"] <= 9000:
                errors.append(where + "elevation_m outside broad land elevation bounds")
            rows.append(row)
    if len(rows) < 2:
        errors.append("Need at least two samples")
    if rows and not errors:
        first = rows[0]
        try:
            check_rain(first)
            if first["rainfall_24h_mm"] is None:
                warnings.append("Incomplete rainfall history. Exposure unavailable.")
            rain = dict(first, requested=rf.LOCATION, end=first["rain_end_ist"],
                        average_intensity_mm_per_hour={
                            str(h): first[f"intensity_{h}h_mm_per_hour"] for h in WINDOWS})
            # The straight chord cannot exceed the road length. Allow 30 cm for
            # six-decimal coordinates and centimetre-rounded cumulative distances.
            previous = None
            for line, point in enumerate(rows, 2):
                lat, lon = point["latitude"], point["longitude"]
                if not (17 <= lat <= 18 and 78 <= lon <= 79):
                    raise ValueError(f"Line {line}: coordinates outside Hyderabad")
                xy = rf.water.PROJECT(lon, lat)
                if previous is not None:
                    step = point["distance_m"] - rows[line-3]["distance_m"]
                    if step <= 0 or dist(previous, xy) > step + 0.30:
                        raise ValueError(f"Line {line}: inconsistent coordinates or distance_m")
                previous = xy
            layer = rf.water.extract_water()
            expected = rf.build_rows(rows, rain, layer, mode=first["mode"])
            for i, (row, reference) in enumerate(zip(rows, expected, strict=True), 2):
                for key in FIELDS[7:14]:
                    a, b = row[key], reference[key]
                    if a == b:
                        continue
                    if (key.startswith("distance_to_") and a is not None and b is not None
                            and a >= 0 and abs(a-b) <= 0.011):
                        continue
                    errors.append(f"Line {i}: {key} inconsistent with route or map")
        except (ValueError, OverflowError) as exc:
            errors.append(str(exc))
    if not labels["0"] + labels["1"]:
        warnings.append("No flood labels. Exclude from supervised training.")
    else:
        warnings.append("Label values checked only. Verify evidence for each label independently.")
    return dict(valid=not errors, row_count=len(rows), column_count=len(fields),
                labelled_rows=labels["0"] + labels["1"], unknown_labels=labels[""],
                dry_labels=labels["0"], flood_labels=labels["1"],
                blank_cells_by_column=dict(blanks), warnings=warnings, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        result = validate(args.csv)
    except (OSError, ValueError, csv.Error, ParseError) as exc:
        result = dict(valid=False, errors=[str(exc)])
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
