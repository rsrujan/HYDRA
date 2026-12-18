"""Offline cost sensitivity check. No routes, predictions or database writes."""
import argparse
import json
from math import isfinite

from . import segment_cache
from .flood_risk_engine import RISK_FACTOR, Router, load_graph
from .segment_features import KINDS


def cost(length, report, proximity, factor):
    """Keep the existing report penalty intact and add one experimental term."""
    for name, value in (("length", length), ("report", report),
                        ("proximity", proximity), ("factor", factor)):
        if type(value) not in (int, float) or not isfinite(value) or value < 0:
            raise ValueError(f"Invalid {name}")
    if length == 0 or report > 1 or proximity > 1:
        raise ValueError("Expected positive length and scores in [0, 1]")
    baseline = length * (1 + RISK_FACTOR * report)
    extra = length * factor * proximity
    if not isfinite(baseline + extra):
        raise ValueError("Cost overflow")
    return dict(length_m=length, report_score=report, proximity=proximity,
                baseline_cost=baseline, extra_cost=extra, combined_cost=baseline + extra)


def evaluate(router, rows, reports, layer, factor):
    if layer not in KINDS:
        raise ValueError("Unknown layer")
    scores = router.scores(reports)
    results = {}
    for row in rows:
        edge = tuple(int(row[k]) for k in ("u", "v", "key"))
        if edge in results or not router.g.has_edge(*edge):
            raise ValueError("Duplicate or unknown edge")
        data = router.g.edges[edge]
        if float(row["length_m"]) != data["length"]:
            raise ValueError("Edge length mismatch")
        value = row[f"{layer}_proximity"]
        if value is None:
            raise ValueError(f"Missing {layer} proximity. Choose a complete layer.")
        results[edge] = cost(float(data["length"]), float(scores[data["idx"]]), value, factor)
    if not results or len(results) != router.g.number_of_edges():
        raise ValueError("Incomplete edge coverage")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Two hypothetical roads only")
    parser.add_argument("--layer", choices=KINDS, default="water")
    parser.add_argument("--factor", type=float, default=0.0, help="Nonnegative sensitivity")
    args = parser.parse_args()
    try:
        if args.demo:
            if args.layer != "water":
                parser.error("The two-road example uses water only")
            examples = {"A": cost(1000, 0, 0.8, args.factor),
                        "B": cost(1300, 0, 0.1, args.factor)}
            detail = dict(roads=examples)
        else:
            rows, status = segment_cache.load()
            router = Router(load_graph())
            # Same fictional report location and severity as the routing audit.
            reports = [dict(latitude=17.4496259, longitude=78.3958652,
                            radius=110, current_risk=0.95)]
            results = evaluate(router, rows, reports, args.layer, args.factor)
            edge = max(results, key=lambda e: results[e]["report_score"])
            detail = dict(cache=status, directed_segments=len(results),
                          report_affected=sum(r["report_score"] > 0 for r in results.values()),
                          changed_costs=sum(r["combined_cost"] > r["baseline_cost"]
                                            for r in results.values()),
                          example_edge=edge, example=results[edge],
                          source=segment_cache.features.water.SOURCE)
    except (ValueError, OSError, KeyError, TypeError, OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(experimental=True, affects_routing=False, layer=args.layer,
                          synthetic_reports=0 if args.demo else 1, report_factor=RISK_FACTOR,
                          proximity_factor=args.factor, **detail), indent=2))


if __name__ == "__main__":
    main()
