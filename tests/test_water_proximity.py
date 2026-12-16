import json
import sys

import pytest
from shapely.geometry import LineString, Polygon, mapping, shape

from backend.engine import water_proximity as water


def point(lon, lat):
    return dict(longitude=lon, latitude=lat)


ROAD = [point(78.39, 17.45), point(78.40, 17.45)]


def collection(geom, kind="water"):
    return {"features": [{"properties": {"kind": kind}, "geometry": mapping(geom)}]}


def test_inventory_and_default_route(tmp_path, monkeypatch, capsys):
    path = tmp_path / "features.geojson"
    monkeypatch.setattr(sys, "argv", ["water", "--geojson", str(path)])
    water.main()
    data = json.loads(capsys.readouterr().out)
    layer = json.loads(path.read_text())
    assert len(layer["features"]) == data["feature_count"] == 11
    assert all(shape(f["geometry"]).is_valid for f in layer["features"])
    assert data["counts"] == {"water": 9, "wetland": 1, "stream": 1}
    assert data["affects_routing"] is False
    nearest = data["nearest_by_kind"]
    assert nearest["water"]["osm_way_id"] == "113164557"
    for kind, distance in (("water", 298.68), ("wetland", 721.73), ("stream", 1060.42)):
        assert nearest[kind]["distance_m"] == pytest.approx(distance, abs=0.1)
        assert not nearest[kind]["intersects"]


def test_stream_crosses_between_vertices():
    stream = LineString([(78.395, 17.449), (78.395, 17.451)])
    result = water.route_proximity(ROAD, collection(stream, "stream"))
    hit = result["nearest_by_kind"]["stream"]
    assert hit["intersects"] and hit["distance_m"] == 0
    assert hit["route_position_m"] == pytest.approx(result["route_length_m"] / 2, abs=0.1)
    assert result["nearest_by_kind"]["water"] is None


def test_inside_polygon():
    polygon = Polygon([(78.38, 17.44), (78.41, 17.44), (78.41, 17.46), (78.38, 17.46)])
    hit = water.route_proximity(ROAD, collection(polygon))["nearest_by_kind"]["water"]
    assert hit["distance_m"] == 0 and hit["intersects"]


def test_unknown_coverage():
    hits = water.route_proximity(ROAD, {"features": []})["nearest_by_kind"]
    assert hits == {"water": None, "stream": None, "wetland": None}


@pytest.mark.parametrize("road", [[], ROAD[:1], [ROAD[0]] * 2, [ROAD[0], {}],
                                  [ROAD[0], point(78, float("nan"))], [ROAD[0], point(78, 99)]])
def test_invalid_input(road):
    with pytest.raises(ValueError):
        water.route_proximity(road, {"features": []})


@pytest.mark.parametrize("refs", [(1, 2, 3, 1), (1, 2, 2, 2), (1, 2, 2, 1)])
def test_broken_area_is_not_silently_skipped(tmp_path, refs):
    path = tmp_path / "test.osm"
    path.write_text('<osm><node id="1" lon="78" lat="17"/><node id="2" lon="79" lat="17"/>'
                    '<way id="9"><tag k="natural" v="water"/>'
                    + ''.join(f'<nd ref="{n}"/>' for n in refs) + '</way></osm>')
    with pytest.raises(ValueError):
        water.extract_water(path)
