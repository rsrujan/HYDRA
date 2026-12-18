# Comparing three routes offline

Run in the project root with the virtual environment active.

```powershell
python -m backend.engine.environmental_route --factor 0
python -m backend.engine.environmental_route --factor 2
python -m backend.engine.environmental_route --factor 5
python -m backend.engine.environmental_route --factor 5 --no-reports
```

The CLI uses HYDRA's default Madhapur endpoints, the Stage 4 cache and one
synthetic report from the routing audit scenario. Use --no-reports to remove
that report and --details to see directed edge keys and coordinates.
The command does not access the report database or change the API or UI.
The Python compare function accepts other supported endpoints and reports.

## How to read the output

Each route gets the same three measurements. Each search minimizes one of them.

| Route | Minimized field | Cost per edge |
| --- | --- | --- |
| shortest | length_m | L |
| risk_aware | baseline_cost | L × (1 + 3H) |
| environmental | combined_cost | L × (1 + 3H + FP) |

L is length in metres, H is the existing hazard report score, F is the factor
and P is proximity to one feature category. Water is the default. Use --layer
wetland or --layer stream to study each separately. Missing scores stop the
comparison, so hotspot requires verified data. Only length_m is actual distance.
Snap gaps are excluded. Averages are weighted by edge length.

Compare the same column across routes at the same factor and layer. On the
current snapshot with one synthetic report and F = 5, the risk-aware path
has combined cost 2606.87 and the environmental path costs 2606.00.
The latter travels about 1.35 extra metres. At F = 2, the same road segments
win both searches. Changing the cost of every edge can leave a path unchanged.

same_as_risk_aware checks the sequence of directed (u, v, key) triples.
Parallel roads can share endpoints. The key identifies the chosen road.
At zero factor the two weighted searches must agree. The implementation
also checks each winning objective against both alternatives.

The extra term can trade off report exposure against proximity. Inspect
average_report_score separately. This demonstration has no safety guarantee,
calibrated multiplier, live flooding estimate or flood probability. A bridge
may cross mapped water. No rainfall or terrain values enter the new term.

Map data © OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
