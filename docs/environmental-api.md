# Environmental assessment API

POST /environmental-assessment accepts the same coordinates and optional
route_type as POST /terrain. The default is shortest. Use risk_aware for
the alternative. The server computes a fresh route from active reports.
Use route_coordinates to check the response against the displayed route.

Run locally with python -m uvicorn backend.api.main:app --port 8001.
In another PowerShell window use the following example.

```powershell
$trip = @{
    start_latitude = 17.4483
    start_longitude = 78.3915
    destination_latitude = 17.455
    destination_longitude = 78.4
    route_type = "risk_aware"
}
$result = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8001/environmental-assessment" -ContentType "application/json" -Body ($trip | ConvertTo-Json)
$result.missing_counts
$result.samples | Select-Object -First 4 sample_index, available_weight, missing, experimental_score
```

Sample coordinates go to Open-Meteo for elevation. The rainfall estimate
is shared across the area. Request analysis explicitly and inform users
before sending coordinates. The local map and review register supply the
remaining inputs. No writes to routing weights or training labels occur.

A zero component counts toward available_weight. Missing components are
null and excluded from the denominator. Missing 24-hour rainfall history
can therefore yield a partial score. A total provider failure returns 503.
An invalid trip returns 400, disconnected endpoints 404 and invalid request
fields 422. Scores use the uncalibrated parameters in environmental-assessment.md.
Do not interpret them as flood probabilities or compare different input sets.
