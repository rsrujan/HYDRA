"""Command-line shortest route on the filtered driving network."""

import networkx as nx

from .flood_risk_engine import DESTINATION, START, Router, load_graph


def find_nearest_node(G, latitude, longitude):
    return Router(G).snap((latitude, longitude))[0]


def calculate_route(G, start, destination):
    router = Router(G)
    u, _ = router.snap(start)
    v, _ = router.snap(destination)
    return nx.shortest_path(G, u, v, weight="length")


if __name__ == "__main__":
    print(calculate_route(load_graph(), START, DESTINATION))
