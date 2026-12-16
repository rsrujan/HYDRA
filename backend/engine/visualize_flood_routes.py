"""Optional Folium exports of the same results as the dashboard."""

import folium

from .flood_risk_engine import BASE_DIR, DESTINATION, START, Router, load_graph
from .hazard_manager import initialize_file, load_active_reports


def main(shortest_only=False):
    initialize_file()
    reports = load_active_reports()
    data = Router(load_graph()).compare(START, DESTINATION, reports)
    view = folium.Map(location=START, zoom_start=15)
    for r in reports:
        folium.Circle(
            [r["latitude"], r["longitude"]],
            radius=r["radius"],
            color="orange",
            tooltip="Unverified demo report",
        ).add_to(view)
    for name, color in [("shortest_route", "blue"), ("risk_aware_route", "green")]:
        if shortest_only and name != "shortest_route":
            continue
        xy = [(c["latitude"], c["longitude"]) for c in data[name]["coordinates"]]
        folium.PolyLine(
            xy,
            color=color,
            dash_array="8 6" if color == "green" else None,
            tooltip=name,
        ).add_to(view)
    out = (
        "madhapur_shortest_route.html"
        if shortest_only
        else "madhapur_flood_routes.html"
    )
    view.fit_bounds(view.get_bounds())
    view.save(str(BASE_DIR / "data/roads" / out))


if __name__ == "__main__":
    main()
