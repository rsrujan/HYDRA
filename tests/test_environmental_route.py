import json
import sys

import networkx as nx
import pytest
from pyproj import CRS
from shapely.geometry import LineString

from backend.engine import environmental_route as er


@pytest.fixture
def parallel():
    g = nx.MultiDiGraph(crs=CRS.from_epsg(32644))
    g.add_node(1, x=220000, y=1930000)
    g.add_node(2, x=220100, y=1930000)
    g.add_edge(1, 2, key=4, length=100)
    line = LineString([(220100, 1930000), (220050, 1930030), (220000, 1930000)])
    g.add_edge(1, 2, key=8, length=117, geometry=line)
    router = er.Router(g)
    router.snap = lambda n: (n, 0)
    rows = [dict(u=1, v=2, key=8, length_m=117, water_proximity=0),
            dict(u=1, v=2, key=4, length_m=100, water_proximity=1)]
    return router, rows


def test_parallel_selection(parallel):
    router, rows = parallel
    routes = er.compare(router, rows, 1, 2, [], factor=2)["routes"]
    assert routes["shortest"]["edges"] == [(1, 2, 4)]
    assert routes["risk_aware"]["combined_cost"] == 300
    third = routes["environmental"]
    assert third["edges"] == [(1, 2, 8)]
    assert third["combined_cost"] == third["length_m"] == 117
    assert len(third["coordinates"]) == 3
    assert third["coordinates"][0] == routes["shortest"]["coordinates"][0]


def test_tied_edges(parallel):
    router, rows = parallel
    router.g[1][2][8]["length"] = rows[0]["length_m"] = 100
    result = er.compare(router, rows, 1, 2, [])
    assert result["same_as_risk_aware"]
    assert result["routes"]["environmental"]["edges"] == [(1, 2, 4)]


def test_one_way(parallel):
    with pytest.raises(nx.NetworkXNoPath):
        er.compare(*parallel, 2, 1, [])


def test_same_node(parallel):
    with pytest.raises(ValueError, match="different"):
        er.compare(*parallel, 1, 1, [])


@pytest.mark.parametrize("factor", [-1, float("nan"), float("inf")])
def test_invalid_factor(parallel, factor):
    with pytest.raises(ValueError):
        er.compare(*parallel, 1, 2, [], factor=factor)


def test_missing(parallel):
    parallel[1][0]["water_proximity"] = None
    with pytest.raises(ValueError, match="Missing"):
        er.compare(*parallel, 1, 2, [])


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    rows, _ = er.segment_cache.load(tmp_path_factory.mktemp("routes"))
    return er.Router(er.load_graph()), rows


@pytest.mark.parametrize("factor", [0, 2, 5])
@pytest.mark.parametrize("active", [False, True])
def test_madhapur(snapshot, factor, active):
    router, rows = snapshot
    reports = [dict(latitude=17.4496259, longitude=78.3958652, radius=110,
                    current_risk=0.95)] if active else []
    args = (er.START, er.DESTINATION, reports)
    original = router.compare(*args)
    result = er.compare(router, rows, *args, factor=factor)
    routes = result["routes"]
    for name in ("shortest", "risk_aware"):
        old = original[name + "_route"]
        assert routes[name]["coordinates"] == old["coordinates"]
        assert routes[name]["length_m"] == pytest.approx(old["distance"])
        assert routes[name]["average_report_score"] == pytest.approx(old["average_risk"])
    assert routes["risk_aware"]["baseline_cost"] == pytest.approx(original["risk_aware_route"]["cost"])
    third = routes["environmental"]
    assert third["combined_cost"] <= routes["risk_aware"]["combined_cost"] + 1e-6
    assert routes["shortest"]["length_m"] <= third["length_m"] + 1e-6
    assert result["affects_routing"] is False
    if factor == 0:
        assert third == routes["risk_aware"]
    if factor == 5 and active:
        assert not result["same_as_risk_aware"]
    assert router.compare(*args) == original


@pytest.mark.parametrize("details", [True, False])
def test_cli(snapshot, monkeypatch, capsys, details):
    router, rows = snapshot
    monkeypatch.setattr(er.segment_cache, "load", lambda: (rows, "hit"))
    monkeypatch.setattr(er, "load_graph", lambda: router.g)
    monkeypatch.setattr(sys, "argv", ["routes", "--no-reports"] + (["--details"] if details else []))
    er.main()
    out = json.loads(capsys.readouterr().out)
    assert out["synthetic_reports"] == 0
    assert ("edges" in out["routes"]["environmental"]) == details
