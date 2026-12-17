"""Historical area rainfall for review only. No incident times inferred."""
import argparse
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from backend.engine.flood_evidence import read_reports
from backend.services.rainfall_service import HOUR, IST, LOCATION

URL = "https://archive-api.open-meteo.com/v1/archive"
WINDOWS = (3, 6, 24)


def bounds(report):
    start = datetime.fromisoformat(report["event_start_ist"]).replace(tzinfo=IST)
    end = datetime.fromisoformat(report["event_end_ist"]).replace(tzinfo=IST)
    return start, end + 24 * HOUR


def fetch(session, report):
    start, stop = bounds(report)
    params = dict(latitude=LOCATION[0], longitude=LOCATION[1], hourly="rain",
                  timezone="GMT", start_date=(start - 24 * HOUR).astimezone(timezone.utc).date(),
                  end_date=(stop - HOUR).astimezone(timezone.utc).date())
    response = session.get(URL, params=params, timeout=(5, 25))
    response.raise_for_status()
    return response.json()


def series(data):
    if data["utc_offset_seconds"] != 0 or data["timezone"] not in ("GMT", "UTC"):
        raise ValueError("Expected UTC timestamps")
    units = data["hourly_units"]
    if units["time"] != "iso8601" or units["rain"] != "mm":
        raise ValueError("Unexpected archive units")
    for key, target in zip(("latitude", "longitude"), LOCATION):
        if not abs(data[key] - target) < 0.5:
            raise ValueError("Unexpected archive grid")
    times, rain = data["hourly"]["time"], data["hourly"]["rain"]
    if not isinstance(times, list) or not isinstance(rain, list):
        raise ValueError("Invalid archive columns")
    result = {}
    for stamp, amount in zip(times, rain, strict=True):
        dt = datetime.strptime(stamp, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        if dt.minute or dt in result:
            raise ValueError("Duplicate or off-hour timestamp")
        if amount is not None and (type(amount) not in (int, float)
                                   or not math.isfinite(amount) or amount < 0):
            raise ValueError("Invalid rainfall")
        result[dt] = amount
    return result


def reconstruct(report, data):
    amounts = series(data)
    start, stop = bounds(report)
    # UTC hour boundaries fall on the half-hour in India.
    end = start + timedelta(minutes=30)
    rows = []
    while end < stop:
        row = dict(report_id=report["report_id"], area=report["area"],
                   status="review_only", window_end_ist=end.isoformat(timespec="minutes"),
                   grid_lat=data["latitude"], grid_lon=data["longitude"],
                   source="Open-Meteo archive", rain_1h_mm=amounts.get(end))
        for hours in WINDOWS:
            values = [amounts.get(end - i * HOUR) for i in range(hours)]
            row[f"rain_{hours}h_mm"] = None if None in values else round(math.fsum(values), 3)
        rows.append(row)
        end += HOUR
    if all(row["rain_1h_mm"] is None for row in rows):
        raise ValueError("No hourly observations for report dates")
    return rows


def summary(rows):
    result = {"report_id": rows[0]["report_id"], "hours": len(rows)}
    for hours in WINDOWS:
        key = f"rain_{hours}h_mm"
        values = [row[key] for row in rows if row[key] is not None]
        result[key] = dict(available=len(values), min=min(values, default=None),
                           max=max(values, default=None))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="New output file, existing files are protected")
    args = parser.parse_args()
    rows, summaries = [], []
    reports = list(read_reports())
    retry = Retry(total=2, backoff_factor=0.5, status_forcelist=(500, 502, 503, 504),
                  respect_retry_after_header=False)
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        for report in reports:
            try:
                group = reconstruct(report, fetch(session, report))
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                raise SystemExit(f"{report['report_id']} archive unavailable: {exc}") from exc
            rows.extend(group)
            summaries.append(summary(group))
    if args.csv:
        with args.csv.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(dict(requested=LOCATION, reports=summaries, row_count=len(rows),
                          labels_created=0, affects_routing=False), indent=2))


if __name__ == "__main__":
    main()
