"""Standalone routing regression check with an isolated synthetic report."""
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import hazard_manager as store
from .flood_risk_engine import DESTINATION, START, Router, load_graph
from .report_submission import submit_hazard_report


def scenarios():
    # Run only in a dedicated CLI/test process. Store configuration is process-wide.
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with patch.dict(os.environ, HYDRA_DB=str(root / "audit.sqlite3")), \
                patch.object(store, "HAZARD_FILE", root / "no-seed.csv"):
            store.initialize_file()
            report = submit_hazard_report(17.4496259, 78.3958652, 0.95, 110, 24)
            start = datetime.fromisoformat(report["reported_at"])
            return {name: store.load_active_reports(start + offset) for name, offset in [
                ("before", -timedelta(microseconds=1)),
                ("fresh", timedelta()),
                ("after_12h", timedelta(hours=12)),
                ("just_before_expiry", timedelta(hours=24, microseconds=-1)),
                ("expired", timedelta(hours=24)),
            ]}


def compare(router, reports):
    result = router.compare(START, DESTINATION, reports)
    short, aware = result["shortest_route"], result["risk_aware_route"]
    # Compare both routes using the SAME objective, even though the shortest
    # path was selected with factor zero.
    def objective(route):
        return route["distance"] * (1 + result["risk_factor"] * route["average_risk"])

    if aware["distance"] + 1e-6 < short["distance"]:
        raise ValueError("Shortest-distance invariant failed")
    if objective(aware) > objective(short) + 1e-6:
        raise ValueError("Weighted-cost invariant failed")
    return dict(active=len(reports),
                severity=round(reports[0]["current_risk"], 6) if reports else None,
                shortest_m=round(short["distance"], 2),
                risk_aware_m=round(aware["distance"], 2),
                extra_m=round(aware["distance"] - short["distance"], 2),
                shortest_score=round(short["average_risk"], 6),
                risk_aware_score=round(aware["average_risk"], 6),
                same_geometry=short["coordinates"] == aware["coordinates"])


def run():
    router = Router(load_graph())
    return {name: compare(router, reports) for name, reports in scenarios().items()}


if __name__ == "__main__":
    print(json.dumps(dict(synthetic=True, scenarios=run()), indent=2))
