"""Print network coverage and a comparison using current reports."""

import networkx as nx

from .flood_risk_engine import DESTINATION, START, Router, load_graph
from .hazard_manager import initialize_file, load_active_reports

if __name__ == "__main__":
    initialize_file()
    g = load_graph()
    print(
        "Nodes",
        len(g),
        "edges",
        g.number_of_edges(),
        "excluded",
        g.graph["excluded"],
        "weak components",
        nx.number_weakly_connected_components(g),
    )
    result = Router(g).compare(START, DESTINATION, load_active_reports())
    print("Snap distances in metres", result["snap_metres"])
    for name in ("shortest_route", "risk_aware_route"):
        print(
            name, {k: float(v) for k, v in result[name].items() if k != "coordinates"}
        )
