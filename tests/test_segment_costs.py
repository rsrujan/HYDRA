import json
import sys

import networkx as nx
import pytest
from pyproj import CRS

from backend.engine import segment_costs as sc


def test_example():
    assert sc.cost(1000, 0, 0.8, 2)["combined_cost"] == 2600
    assert sc.cost(1300, 0, 0.1, 2)["combined_cost"] == 1560


def test_preserve_report():
    result = sc.cost(100, 0.5, 0.2, 2)
    assert result["baseline_cost"] == 250
    assert result["combined_cost"] == 290
    assert sc.cost(100, 0.5, 1, 0)["combined_cost"] == 250


@pytest.mark.parametrize("args", [(0, 0, 0, 1), (1, -1, 0, 0), (1, 1.1, 0, 0),
                                  (1, 0, 1.1, 0), (1, 0, None, 1), (1, 0, 0, -1),
                                  (1, 0, 0, True), (1, 0, float("nan"), 2),
                                  (1, 0, 0, float("inf")), (1e308, 1, 1, 2)])
def test_invalid(args):
    with pytest.raises(ValueError):
        sc.cost(*args)


@pytest.fixture
def network():
    graph = nx.MultiDiGraph(crs=CRS.from_epsg(32644))
    graph.add_node(1, x=220000, y=1930000)
    graph.add_node(2, x=220100, y=1930000)
    graph.add_edge(1, 2, length=100)
    graph.add_edge(1, 2, length=120)
    rows = [dict(u="1", v="2", key=str(k), length_m=str(100 + 20*k),
                 water_proximity=k, hotspot_proximity=None) for k in [1, 0]]
    return sc.Router(graph), rows


def test_parallel_edges_and_report(network):
    router, rows = network
    lon, lat = router.reverse(220050, 1930000)
    reports = [dict(longitude=lon, latitude=lat, radius=100, current_risk=0.5)]
    before = router.route(1, 2, router.scores(reports), sc.RISK_FACTOR)
    results = sc.evaluate(router, rows, reports, "water", 2)
    assert results[1, 2, 1]["extra_cost"] == 240
    assert results[1, 2, 0]["combined_cost"] == pytest.approx(before["cost"])
    assert router.route(1, 2, router.scores(reports), sc.RISK_FACTOR) == before


@pytest.mark.parametrize("case", ["missing", "duplicate", "unknown", "length", "hotspot", "bad"])
def test_bad_join(network, case):
    router, rows = network
    if case == "missing":
        rows.pop()
    elif case == "duplicate":
        rows.append(rows[0])
    elif case == "unknown":
        rows[0]["key"] = "5"
    elif case == "length":
        rows[0]["length_m"] = "999"
    with pytest.raises(ValueError):
        sc.evaluate(router, rows, [], case if case in ("bad", "hotspot") else "water", 2)


def test_demo(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["costs", "--demo", "--factor", "2"])
    sc.main()
    summary = json.loads(capsys.readouterr().out)
    assert summary["affects_routing"] is False
    assert summary["roads"]["B"]["combined_cost"] == 1560
