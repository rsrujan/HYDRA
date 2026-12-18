import csv
import json
import sys

import networkx as nx
import pytest
from pyproj import CRS
from shapely import STRtree
from shapely.geometry import LineString

from backend.engine import segment_features as sf
from backend.engine.flood_risk_engine import START, DESTINATION


@pytest.fixture
def small():
    g = nx.MultiDiGraph(crs=CRS.from_epsg(32644))
    g.add_node(1, x=0, y=0)
    g.add_node(2, x=100, y=0)
    g.add_edge(1, 2, length=100, osmid=[11, 12])
    g.add_edge(1, 2, length=102, osmid=13,
               geometry=LineString([(0, 0), (50, 10), (100, 0)]))
    g.add_edge(2, 1, length=100, osmid=11)
    return sf.Router(g)


def indexes():
    return sf.build_indexes({"features": []}, {"A": (50, 10), "B": (150, 80)})


def test_full_geometry_and_keys(small):
    rows = list(sf.extract(small, indexes()))
    assert [(r["u"], r["v"], r["key"]) for r in rows] == [(1, 2, 0), (1, 2, 1), (2, 1, 0)]
    assert [r["distance_to_hotspot_m"] for r in rows] == [10, 0, 10]
    assert rows[0]["osm_way_ids"] == "11|12"
    assert all(r["distance_to_water_m"] is None for r in rows)


def test_crossing():
    stream = LineString([(50, -10), (50, 10)])
    assert sf.gap(LineString([(0, 0), (100, 0)]), STRtree([stream])) == 0


@pytest.mark.parametrize("length", [0, -1, float("nan"), float("inf")])
def test_invalid_length(small, length):
    small.g[1][2][0]["length"] = length
    with pytest.raises(ValueError, match="Invalid road"):
        list(sf.extract(small, indexes()))


def test_units(small):
    small.g.graph["crs"] = CRS.from_epsg(4326)
    with pytest.raises(ValueError, match="UTM"):
        list(sf.extract(small, indexes()))


def test_wrong_layer():
    with pytest.raises(ValueError, match="Unexpected"):
        sf.build_indexes({"features": [{"properties": {"kind": "hotspot"}}]}, {})


def test_snapshot():
    router = sf.Router(sf.load_graph())
    before = router.compare(START, DESTINATION, [])
    layers = sf.build_indexes(sf.water.extract_water(), {})
    rows = list(sf.extract(router, layers))
    assert len(rows) == router.g.number_of_edges() > 0
    assert {(r["u"], r["v"], r["key"]) for r in rows} == set(router.g.edges(keys=True))
    assert all(r["distance_to_hotspot_m"] is None for r in rows)
    for kind in sf.KINDS[:3]:
        assert all(r[f"distance_to_{kind}_m"] >= 0 for r in rows)
        assert rows[0][f"distance_to_{kind}_m"] == round(
            min(router.lines[0].distance(g) for g in layers[kind].geometries), 3)
    assert router.compare(START, DESTINATION, []) == before


def test_csv(small, monkeypatch, tmp_path, capsys):
    path = tmp_path / "roads.csv"
    monkeypatch.setattr(sys, "argv", ["segments", "--csv", str(path)])
    monkeypatch.setattr(sf, "load_graph", lambda: small.g)
    monkeypatch.setattr(sf.water, "extract_water", lambda: {"features": []})
    monkeypatch.setattr(sf.sites, "reviewed", lambda path: {})
    sf.main()
    summary = json.loads(capsys.readouterr().out)
    assert summary["affects_routing"] is False
    assert summary["directed_segments"] == 3
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 3
    assert rows[0]["distance_to_hotspot_m"] == ""
    path.write_text("keep")
    with pytest.raises(SystemExit):
        sf.main()
    assert path.read_text() == "keep"
