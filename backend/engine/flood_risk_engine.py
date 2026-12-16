"""Directed vehicle routing on the supplied Madhapur snapshot."""

from pathlib import Path
from xml.etree import ElementTree

import networkx as nx
import numpy as np
import osmnx as ox
import shapely
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point

BASE_DIR = Path(__file__).resolve().parents[2]
GRAPH_FILE = BASE_DIR / "data/roads/madhapur_drive.graphml"
START = (17.4483, 78.3915)
DESTINATION = (17.455, 78.4)
RISK_FACTOR = 3.0
DRIVE = set(
    "residential service tertiary secondary primary living_street unclassified primary_link secondary_link tertiary_link motorway motorway_link trunk trunk_link".split()
)


def values(value):
    return set(value if isinstance(value, list) else [value])


def restricted_ways():
    # Simplified GraphML does not preserve all vehicle-specific tags.
    blocked = set()
    for _, way in ElementTree.iterparse(GRAPH_FILE.with_name("madhapur_roads.osm")):
        if way.tag == "way":
            if any(
                tag.get("k") in {"motorcar", "motor_vehicle", "vehicle", "access"}
                and tag.get("v") not in {"yes", "permissive", "designated"}
                for tag in way.findall("tag")
            ):
                blocked.add(int(way.get("id")))
            way.clear()
    return blocked


def drivable(edge, blocked):
    return (
        values(edge.get("highway", "")) <= DRIVE
        and values(edge.get("access", "yes")) <= {"yes", "permissive", "designated"}
        and not values(edge["osmid"]) & blocked
    )


def load_graph():
    g = ox.load_graphml(GRAPH_FILE)
    original = g.number_of_edges()
    blocked = restricted_ways()
    g.remove_edges_from(
        [
            (u, v, k)
            for u, v, k, d in g.edges(data=True, keys=True)
            if not drivable(d, blocked)
        ]
    )
    g.remove_nodes_from(list(nx.isolates(g)))
    g = ox.project_graph(g, to_crs="EPSG:32644")
    g.graph["excluded"] = original - g.number_of_edges()
    return g


class Router:
    def __init__(self, g):
        self.g = g
        self.project = Transformer.from_crs(
            4326, g.graph["crs"], always_xy=True
        ).transform
        self.reverse = Transformer.from_crs(
            g.graph["crs"], 4326, always_xy=True
        ).transform
        self.nodes = list(g)
        self.tree = cKDTree([(g.nodes[n]["x"], g.nodes[n]["y"]) for n in self.nodes])
        self.lines = []
        for u, v, d in g.edges(data=True):
            d["idx"] = len(self.lines)
            line = d.get("geometry")
            if line is None:
                line = LineString([(g.nodes[n]["x"], g.nodes[n]["y"]) for n in (u, v)])
            self.lines.append(line)
        self.index = shapely.STRtree(self.lines)

    def snap(self, point):
        lat, lon = point
        if not (17.435 <= lat <= 17.462 and 78.377 <= lon <= 78.406):
            raise ValueError(
                "Choose points in Madhapur within 300 m of a mapped road node."
            )
        dist, i = self.tree.query(self.project(lon, lat))
        if dist > 300:
            raise ValueError(
                "Select a point within 300 m of a mapped road node in Madhapur."
            )
        return self.nodes[i], float(dist)

    def scores(self, reports):
        # Per-request array keeps concurrent requests independent.
        risk = np.zeros(len(self.lines))
        for r in reports:
            p = Point(self.project(r["longitude"], r["latitude"]))
            radius = r["radius"]
            ids = self.index.query(p, predicate="dwithin", distance=radius)
            distance = shapely.distance(self.index.geometries[ids], p)
            risk[ids] = np.maximum(
                risk[ids], r["current_risk"] * (1 - distance / radius)
            )
        return risk

    def route(self, start, end, scores, factor):
        def cost(d):
            return d["length"] * (1 + factor * scores[d["idx"]])

        def weight(u, v, edges):
            return min(cost(d) for d in edges.values())

        path = nx.shortest_path(self.g, start, end, weight=weight)
        points = []
        distance = exposure = 0.0
        for u, v in zip(path, path[1:]):
            d = min(self.g[u][v].values(), key=cost)
            distance += d["length"]
            exposure += d["length"] * scores[d["idx"]]
            xy = list(self.lines[d["idx"]].coords)
            node = self.g.nodes[u]
            if Point(xy[-1]).distance(Point(node["x"], node["y"])) < 1:
                xy.reverse()
            points.extend(xy[1:] if points else xy)
        lon, lat = self.reverse(*zip(*points))
        return dict(
            distance=distance,
            cost=distance + factor * exposure,
            average_risk=exposure / distance,
            nodes=len(path),
            coordinates=[dict(latitude=y, longitude=x) for x, y in zip(lon, lat)],
        )

    def compare(self, start, end, reports):
        u, a = self.snap(start)
        v, b = self.snap(end)
        if u == v:
            raise ValueError(
                "Both points resolve to the same junction. Move one farther away."
            )
        risk = self.scores(reports)
        return dict(
            shortest_route=self.route(u, v, risk, 0),
            risk_aware_route=self.route(u, v, risk, RISK_FACTOR),
            risk_factor=RISK_FACTOR,
            hazard_data_type="simulated_and_manual_demo_reports",
            active_reports=len(reports),
            snap_metres=[round(a), round(b)],
        )
