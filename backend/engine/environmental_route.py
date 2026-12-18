"""Offline comparison of three routing objectives on the same directed graph."""
import argparse
import json
from math import fsum, isfinite

import networkx as nx
from shapely.geometry import Point

from . import segment_cache
from .flood_risk_engine import DESTINATION, START, Router, load_graph
from .segment_costs import evaluate
from .prepared_segments import PreparedLayer
from .segment_features import KINDS
from .water_proximity import SOURCE

OBJECTIVES = {"shortest": "length_m", "risk_aware": "baseline_cost",
              "environmental": "combined_cost"}


def select(router, costs, start, end, objective):
    def best(u, v, edges):
        return min(edges, key=lambda k: costs[u, v, k][objective])

    def weight(u, v, edges):
        return costs[u, v, best(u, v, edges)][objective]

    path = nx.shortest_path(router.g, start, end, weight=weight)
    edges = [(u, v, best(u, v, router.g[u][v])) for u, v in zip(path, path[1:])]
    rows = [costs[e] for e in edges]
    totals = {name: fsum(r[name] for r in rows) for name in OBJECTIVES.values()}
    distance = totals["length_m"]
    if not all(map(isfinite, totals.values())):
        raise ValueError("Non-finite route totals")
    points = []
    for u, v, k in edges:
        xy = list(router.lines[router.g[u][v][k]["idx"]].coords)
        node = router.g.nodes[u]
        if Point(xy[-1]).distance(Point(node["x"], node["y"])) < 1:
            xy.reverse()
        points.extend(xy[1:] if points else xy)
    lon, lat = router.reverse(*zip(*points))
    return dict(**totals, edges=edges, edge_count=len(edges),
                coordinates=[dict(latitude=y, longitude=x) for x, y in zip(lon, lat)],
                average_report_score=fsum(r["length_m"] * r["report_score"] for r in rows) / distance,
                average_proximity=fsum(r["length_m"] * r["proximity"] for r in rows) / distance)


def compare(router, rows, start, end, reports, *, layer="water", factor=0.0):
    u, a = router.snap(start)
    v, b = router.snap(end)
    if u == v:
        raise ValueError("Select two different road nodes")
    if isinstance(rows, PreparedLayer):
        costs = rows.costs(router, reports, layer, factor)
    else:
        costs = evaluate(router, rows, reports, layer, factor)
    routes = {name: select(router, costs, u, v, metric)
              for name, metric in OBJECTIVES.items()}
    for name, metric in OBJECTIVES.items():
        if routes[name][metric] > min(r[metric] for r in routes.values()) + 1e-6:
            raise ValueError(f"Failed objective check for {name}")
    same = routes["risk_aware"]["edges"] == routes["environmental"]["edges"]
    if factor == 0 and not same:
        raise ValueError("Zero factor changed the risk-aware path")
    return dict(experimental=True, affects_routing=False, layer=layer, factor=factor,
                snap_metres=[round(a), round(b)], report_count=len(reports),
                same_as_risk_aware=same, routes=routes, source=SOURCE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layer", choices=KINDS, default="water")
    parser.add_argument("--factor", type=float, default=0.0)
    parser.add_argument("--no-reports", action="store_true")
    parser.add_argument("--details", action="store_true", help="Include edge keys and coordinates")
    args = parser.parse_args()
    reports = [] if args.no_reports else [dict(latitude=17.4496259, longitude=78.3958652,
                                              radius=110, current_risk=0.95)]
    try:
        rows, _ = segment_cache.load()
        result = compare(Router(load_graph()), rows, START, DESTINATION, reports,
                         layer=args.layer, factor=args.factor)
        result["synthetic_reports"] = len(reports)
        if not args.details:
            for route in result["routes"].values():
                del route["edges"], route["coordinates"]
        print(json.dumps(result, indent=2, allow_nan=False))
    except (nx.NetworkXNoPath, OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
