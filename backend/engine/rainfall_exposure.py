"""Experimental rainfall exposure for one location. No routing or flood prediction."""

import argparse
import json
import math

# Illustrative parameters only. These have not been calibrated for Hyderabad.
WEIGHTS = (1.0, 0.6, 0.2)
REFERENCE_MM = 100.0
WINDOWS = (3, 6, 24)


def calculate_exposure(summary):
    """Use nested totals ending at the same hour from get_recent_rainfall()."""
    totals = [summary.get(f"rainfall_{h}h_mm") for h in WINDOWS]
    missing = []
    previous = 0.0
    for hours, value in zip(WINDOWS, totals):
        if value is None:
            missing.append(hours)
            continue
        if (type(value) not in (int, float) or not math.isfinite(value)
                or value < previous):
            raise ValueError("Rainfall totals must be finite, nonnegative and nondecreasing.")
        previous = value

    result = {
        "experimental": True,
        "affects_routing": False,
        "end": summary.get("end"),
        "missing_windows_hours": missing,
        "weighted_mm": None,
        "reference_mm": REFERENCE_MM,
        "exposure_score": None,
    }
    if missing:
        return result

    # Subtract the shorter window so that every hour contributes exactly once.
    last3, last6, last24 = totals
    amounts = (last3, last6 - last3, last24 - last6)
    weighted = math.fsum(mm * weight for mm, weight in zip(amounts, WEIGHTS))
    result["rainfall_mm_by_age"] = dict(zip(("0-3h", "3-6h", "6-24h"), amounts))
    result["weighted_mm"] = weighted
    result["exposure_score"] = min(weighted / REFERENCE_MM, 1.0)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Use fixed offline sample data")
    args = parser.parse_args()
    if args.demo:
        data = {"rainfall_3h_mm": 50, "rainfall_6h_mm": 80, "rainfall_24h_mm": 100}
    else:
        from backend.services.rainfall_service import get_recent_rainfall, WeatherUnavailable

        try:
            data = get_recent_rainfall()
        except WeatherUnavailable as exc:
            raise SystemExit(str(exc)) from exc
    print(json.dumps({"demo": args.demo, **calculate_exposure(data)}, indent=2))
