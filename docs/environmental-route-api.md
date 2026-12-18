# Experimental route comparison API

POST /routes/environmental compares three routes on the Madhapur graph.
The existing POST /routes still serves two routes. The dashboard is unchanged.

Start the local server from the project root, unless it is already running
with the new code. Use another PowerShell window for the request.

```powershell
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8001
```

```powershell
$trip = @{
    start_latitude = 17.4483
    start_longitude = 78.3915
    destination_latitude = 17.455
    destination_longitude = 78.4
    layer = "water"
    factor = 5
}
$result = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8001/routes/environmental" -ContentType "application/json" -Body ($trip | ConvertTo-Json)
$result | Select-Object report_count, factor, same_as_risk_aware
$result.routes.environmental | Select-Object length_m, combined_cost, edge_count
```

Send numeric coordinates and a numeric factor from 0 through 10 inclusive.
This API limit is an experimental design choice. Factor defaults to 0.
The default layer is water. Other choices are wetland, stream and hotspot.
Every segment must have a value for the chosen layer, even at factor zero.

The endpoint reads the static cache with fingerprint checks and uses one
active report snapshot per comparison. The cache directory must be writable
for a cold build. The API adds no synthetic scenario. Demo and manual reports
in the server database can influence paths. Compare report_count with the
offline test setup before interpreting different results.

The routes object contains shortest, risk_aware and environmental. Each has
length_m, edge_count, coordinates (latitude and longitude), baseline_cost,
combined_cost, average_report_score and average_proximity. Compare costs
within a single request. Only length_m measures travel distance, excluding
the two snap_metres gaps. See environmental-route.md for the formula.

same_as_risk_aware compares directed edges. At factor 0 it must be true.
At factor 5 either result is possible. affects_routing is false because this
experiment leaves the existing application routes unchanged. The new third
route itself uses the requested penalty. Scores do not predict flood depth,
road passability or safety. Rainfall and terrain are excluded.

| HTTP status | Meaning |
| --- | --- |
| 200 | All three paths calculated |
| 400 | Outside coverage or both endpoints snap to one junction |
| 404 | No connecting driving path |
| 422 | Invalid payload, unknown field or unsupported factor or layer |
| 503 | Missing layer data, unavailable reports or comparison failure |

Map data © OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
