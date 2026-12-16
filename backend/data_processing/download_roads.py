from pathlib import Path

import osmnx as ox

BASE_DIR = Path(__file__).resolve().parents[2]

OSM_FILE = BASE_DIR / "data" / "roads" / "madhapur_roads.osm"
OUTPUT_FILE = BASE_DIR / "data" / "roads" / "madhapur_drive.graphml"


def load_road_network():
    print("\nLoading Madhapur OSM data locally...")

    try:
        G = ox.graph_from_xml(filepath=OSM_FILE, simplify=True, retain_all=False)

        print("\nRoad network loaded successfully!")
        print("Total nodes:", len(G.nodes))
        print("Total edges:", len(G.edges))

        ox.io.save_graphml(G, filepath=OUTPUT_FILE)

        print("\nGraph saved successfully!")
        print("Location:", OUTPUT_FILE)

        return G

    except Exception as error:
        print("\nError loading OSM data:")
        print(error)
        return None


if __name__ == "__main__":
    graph = load_road_network()

    if graph is not None:
        print("\nStep 3 completed!")
