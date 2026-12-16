from pathlib import Path

import folium
import osmnx as ox
from shapely.geometry import LineString, MultiLineString

# Project paths
BASE_DIR = Path(__file__).resolve().parents[2]

GRAPH_FILE = BASE_DIR / "data" / "roads" / "madhapur_drive.graphml"
OUTPUT_FILE = BASE_DIR / "data" / "roads" / "madhapur_roads_map.html"

# Madhapur center
CENTER_POINT = (17.4483, 78.3915)


def create_road_map():

    print("\nLoading Madhapur road network...")

    if not GRAPH_FILE.exists():
        print("GraphML file not found:", GRAPH_FILE)
        return

    # Load saved road graph
    G = ox.io.load_graphml(filepath=GRAPH_FILE)

    print("Graph loaded successfully!")
    print("Nodes:", len(G.nodes))
    print("Edges:", len(G.edges))

    # Create base map
    road_map = folium.Map(location=CENTER_POINT, zoom_start=14, tiles="OpenStreetMap")

    # Convert graph edges into GeoDataFrame
    nodes, edges = ox.graph_to_gdfs(G)

    road_layer = folium.FeatureGroup(name="Madhapur Road Network", show=True)

    print("\nDrawing roads on map...")

    for _, edge in edges.iterrows():
        geometry = edge.geometry

        if geometry is None:
            continue

        # Handle normal and multi-part road geometries
        if isinstance(geometry, LineString):
            lines = [geometry]

        elif isinstance(geometry, MultiLineString):
            lines = list(geometry.geoms)

        else:
            continue

        for line in lines:
            # Shapely coordinates are (longitude, latitude)
            coordinates = [[lat, lon] for lon, lat in line.coords]

            if len(coordinates) < 2:
                continue

            folium.PolyLine(
                locations=coordinates, color="blue", weight=2, opacity=0.7
            ).add_to(road_layer)

    road_layer.add_to(road_map)

    # Mark the approximate center
    folium.Marker(
        location=CENTER_POINT,
        popup="Madhapur Center",
        tooltip="Madhapur",
        icon=folium.Icon(color="red", icon="info-sign"),
    ).add_to(road_map)

    folium.LayerControl().add_to(road_map)

    # Save HTML map
    road_map.save(str(OUTPUT_FILE))

    print("\nInteractive map created successfully!")
    print("Map location:", OUTPUT_FILE)
    print("\nStep 4 completed!")


if __name__ == "__main__":
    create_road_map()
