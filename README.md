# HYDRA • Madhapur, Hyderabad

Compare a shortest driving route with one that trades distance for lower exposure to reported hazards. The dashboard runs on a local FastAPI server. It uses a bundled OpenStreetMap road snapshot and unverified reports. This is a demonstration for studying route choices. It cannot determine whether a road is passable.

![A manual report changes the selected route](docs/dashboard.png)

## Start on Windows

1. Extract the complete ZIP into a new folder. Keep the original project and its virtual environment separate.
2. Install 64-bit Python 3.12 with the Windows Python launcher. Double-click **Run-HYDRA.cmd**. Internet access is required to install packages.
3. Choose **Y** to refresh two simulated reports for 24 hours, or **N** to keep the current database unchanged. The first launch imports the simulated sample CSV, including expired records. Only active, unexpired records appear.
4. Wait for “Application startup complete” and open [the dashboard](http://127.0.0.1:8001/). Press **Calculate routes**. Stop with Ctrl+C. If another server uses port 8001, stop that server first.

### Manual installation in PowerShell

Run from the extracted folder. Activation is optional.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.engine.hazard_manager
.\.venv\Scripts\python.exe -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8001
```

Skip the hazard manager command for a run without renewed simulations. After setup, the primary dashboard and local road layer work offline. The optional Folium exports and Swagger UI may request remote resources.

## Try a report

With the default trip, select **Report a hazard**. Pick a point on the map or use latitude 17.4496259 and longitude 78.3958652. Set severity to 0.95, radius to 110 m and expiry to 24 hours. Submit once. Check the manual label, orange zone, distance and score changes. The dashboard recalculates an existing comparison. It refreshes at report expiry. Use **Refresh reports** for changes made by other clients. Reset clears the trip only.

The default trip runs from 17.4483, 78.3915 to 17.455, 78.4. The blue line shows the shortest route. Green dashes show the alternative. The gaps between the selected coordinates and the nearest road nodes are excluded. A zero score means this model found no exposure to the current reports. Flood conditions can still be unknown.

## How it works

| Component | Role |
| --- | --- |
| frontend | HTML, CSS, JavaScript, local Leaflet and road polylines |
| backend/api/main.py | Starts the router and database, validates requests and serves the dashboard |
| backend/engine/flood_risk_engine.py | Filters roads, projects geometry to EPSG:32644, snaps points, compares directed paths |
| backend/engine/hazard_manager.py | Imports CSV once, manages SQLite, expires reports and applies time decay |
| backend/engine/report_submission.py | Saves manual reports in transactions |
| backend/engine/road_layer.py | Generates the local road layer from the filtered graph |
| tests | API, routing, storage, concurrency and Chromium tests |

The raw graph has 2,850 nodes and 6,859 directed edges. HYDRA keeps supported road types and checks access tags in both GraphML and the source OSM ways. It excludes unknown road classes and restricted segments, including mixed paths. After removal of isolated nodes, 2,304 nodes and 5,182 edges remain across eight weakly connected components. Some endpoints cannot be connected. This conservative filter cannot verify turn restrictions, physical barriers, temporary closures or current access.

The engine finds the nearest node within 300 m for each endpoint. A spatial index finds road geometries within each hazard radius. For each road segment, the strongest applicable contribution is used. Distances are measured to the full segment, so a small overlap can penalize a long segment. Each request has an independent score array.

- Current severity = initial severity × 2^(-age in hours / 12).
- Segment score = maximum of current severity × max(0, 1 − distance / radius). No reports gives zero.
- Shortest route minimizes total length. The alternative minimizes the sum of length × (1 + 3 × segment score).
- Route score is the distance-weighted mean of segment scores. Relative change compares scores, not probabilities.

## API and data

Use [interactive API docs](http://127.0.0.1:8001/docs) with the server running.

| Endpoint | Purpose |
| --- | --- |
| GET /health | Database access, graph counts, active reports |
| GET /hazards | Unexpired reports with age, source, original severity, current score and expiry |
| POST /hazards | latitude, longitude, severity (0–1), radius (positive, up to 2,000 m), expiry_hours (1 minute–168 hours) |
| POST /routes | start_latitude, start_longitude, destination_latitude, destination_longitude |

Coordinates must be inside the supplied extract bounds, 17.435–17.462 N and 78.377–78.406 E. Invalid fields return 422. Invalid areas and identical snapped nodes return 400. Disconnected trips return 404. SQLite failures return 503.

The database defaults to data/hazards/hydra.sqlite3. Set HYDRA_DB for a different writable location. Back up this file with the server stopped. The sample CSV remains untouched. Expired rows stay in storage. Tests use temporary databases. The two demo IDs are renewed independently of manual reports.

## Verification and maintenance

Using the same Python environment, run these commands from the project root. The Chromium test starts its own temporary server.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests/browser.py
.\.venv\Scripts\python.exe -m backend.engine.inspect_network
```

Optional modules run via python -m from the root. Use backend.engine.visualize_flood_routes or backend.engine.visualize_route to create updated Folium HTML files. Historical HTML outputs are excluded from this release. The OSM extract omits contributor identifiers. The original GraphML is included. After changing road inputs, regenerate the dashboard layer with backend.engine.road_layer and update the snapshot regression tests. The data_processing utilities work on raw roads before vehicle filtering.

## Container and sharing

```powershell
docker build -t hydra-demo .
docker run --rm -p 127.0.0.1:8001:8001 -v hydra-state:/state hydra-demo
```

Use locally. This demo has no sign-in, moderation or per-user rate limits. Keep private location reports out of public repositories. Before a public rollout, review location retention and access controls, add abuse prevention and monitoring, and validate against observed flooding and independently verified road conditions. No live weather, elevation, sensors or flood prediction model are included.

Road data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). The derived road database is available under that license. Leaflet notices are in frontend/vendor/LICENSE.txt. See TEST-RESULTS.md for measured results and limitations.
