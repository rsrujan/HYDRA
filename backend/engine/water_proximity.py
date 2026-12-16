"""Offline analysis of mapped water features along a Madhapur route."""

import argparse
import json
from collections import Counter
from math import isfinite
from pathlib import Path
from xml.etree import ElementTree

from pyproj import Transformer
from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import nearest_points
from shapely import transform

OSM = Path(__file__).resolve().parents[2] / "data/roads/madhapur_roads.osm"
SOURCE = "© OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright"
PROJECT = Transformer.from_crs(4326, 32644, always_xy=True).transform
REVERSE = Transformer.from_crs(32644, 4326, always_xy=True).transform


def extract_water(path=OSM):
    """Read standalone ways in the trusted local snapshot, preserving full geometries."""
    root = ElementTree.parse(path).getroot()
    nodes = {n.get("id"): (float(n.get("lon")), float(n.get("lat")))
             for n in root.findall("node")}
    features = []
    for way in root.findall("way"):
        tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
        kind = tags.get("natural")
        if kind not in ("water", "wetland"):
            if tags.get("waterway") != "stream":
                continue
            kind = "stream"
        key = way.attrib["id"]
        refs = [nd.get("ref") for nd in way.findall("nd")]
        if len(refs) < 2 or any(ref not in nodes for ref in refs):
            raise ValueError(f"Missing nodes in water way {key}")
        coords = [nodes[ref] for ref in refs]
        if any(not (-180 <= x <= 180 and -90 <= y <= 90) for x, y in coords):
            raise ValueError(f"Invalid coordinates in way {key}")
        if kind == "stream":
            geom = LineString(coords)
        else:
            if len(refs) < 4 or refs[0] != refs[-1]:
                raise ValueError(f"Unclosed water area {key}")
            geom = Polygon(coords)
        if not geom.is_valid or geom.is_empty:
            raise ValueError(f"Invalid water geometry {key}")
        properties = dict(osm_way_id=key, kind=kind, name=tags.get("name"),
                          subtype=tags.get(kind))
        features.append(dict(type="Feature", properties=properties, geometry=mapping(geom)))
    return dict(type="FeatureCollection", attribution=SOURCE, features=features)


def route_proximity(coordinates, collection):
    """Minimum planar separation in UTM 44N, including points between road vertices."""
    from shapely.geometry import shape

    xy = [(p.get("longitude"), p.get("latitude")) for p in coordinates]
    if len(xy) < 2 or any(type(v) not in (int, float) or not isfinite(v)
                          or abs(v) > limit for pair in xy
                          for v, limit in zip(pair, (180, 90))):
        raise ValueError("Expected at least two valid geographical coordinates.")
    line = transform(LineString(xy), PROJECT, interleaved=False)
    if not line.is_valid or not line.length:
        raise ValueError("Invalid route geometry.")
    nearest = dict(water=None, wetland=None, stream=None)
    for feature in collection["features"]:
        props = feature["properties"]
        kind = props["kind"]
        geom = transform(shape(feature["geometry"]), PROJECT, interleaved=False)
        distance = line.distance(geom)
        if not isfinite(distance):
            raise ValueError("Invalid water geometry.")
        if nearest[kind] is not None and distance >= nearest[kind]["distance_m"]:
            continue
        road_point, water_point = nearest_points(line, geom)
        def location(point):
            lon, lat = REVERSE(point.x, point.y)
            return dict(latitude=round(lat, 7), longitude=round(lon, 7))
        nearest[kind] = dict(**props, distance_m=distance, intersects=line.intersects(geom),
                             route_position_m=round(line.project(road_point), 2),
                             route_point=location(road_point), feature_point=location(water_point))
    for item in nearest.values():
        if item is not None:
            item["distance_m"] = round(item["distance_m"], 2)
    return dict(affects_routing=False, route_length_m=round(line.length, 2),
                nearest_by_kind=nearest,
                interpretation="Mapped features only. Drainage capacity and flood risk are unknown.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", action="store_true", help="Skip route calculation")
    parser.add_argument("--geojson", type=Path, help="Create a new GeoJSON file without overwriting")
    parser.add_argument("--start", type=float, nargs=2, metavar=("LAT", "LON"))
    parser.add_argument("--end", type=float, nargs=2, metavar=("LAT", "LON"))
    args = parser.parse_args()
    collection = extract_water()
    counts = Counter(f["properties"]["kind"] for f in collection["features"])
    result = dict(source=SOURCE, feature_count=len(collection["features"]), counts=dict(counts))
    if args.geojson:
        with args.geojson.open("x", encoding="utf-8") as out:
            json.dump(collection, out, allow_nan=False)
    if not args.inventory:
        from backend.engine.flood_risk_engine import START, DESTINATION, Router, load_graph
        from networkx import NetworkXNoPath

        router = Router(load_graph())
        try:
            route = router.compare(args.start or START, args.end or DESTINATION, [])["shortest_route"]
        except (ValueError, NetworkXNoPath) as exc:
            parser.error(str(exc))
        result["route_type"] = "shortest"
        result.update(route_proximity(route["coordinates"], collection))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
