"""Generate the bundled offline road layer after changing the road snapshot."""

import json

from .flood_risk_engine import BASE_DIR, Router, load_graph, values


def export(router):
    roads = [[], []]
    seen = set()
    for u, v, e in router.g.edges(data=True):
        key = (min(u, v), max(u, v), e["length"])
        if key in seen:
            continue
        seen.add(key)
        major = bool(values(e["highway"]) & {"primary", "secondary", "tertiary"})
        roads[major].append(
            [
                [round(lat, 6), round(lon, 6)]
                for lon, lat in (
                    router.reverse(x, y) for x, y in router.lines[e["idx"]].coords
                )
            ]
        )
    (BASE_DIR / "frontend/roads.json").write_text(
        json.dumps(roads, separators=(",", ":"))
    )


if __name__ == "__main__":
    export(Router(load_graph()))
