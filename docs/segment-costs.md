# Stage 5 — Offline cost experiment

Use the activated environment in the project root.

```powershell
python -m backend.engine.segment_costs --demo --factor 2
python -m backend.engine.segment_costs
python -m backend.engine.segment_costs --layer water --factor 2
```

The demo uses two hypothetical roads without reports. Each full graph run
uses one synthetic report at the routing audit location with severity 0.95
and radius 110 m. No user reports are read or saved. The static cache may be
created or rebuilt. Scores and costs from this experiment stay in memory.

## Reading the result

For an edge of length L metres, H is the existing report score and P is
one cached proximity score. The report multiplier comes from RISK_FACTOR
(currently 3). The proximity multiplier F defaults to zero.

    baseline_cost = L * (1 + 3 * H)
    extra_cost    = L * F * P
    combined_cost = baseline_cost + extra_cost

The cost is a comparison weight. The distance is still L. At F = 2 and H = 0,
road A costs 1000 * (1 + 2 * 0.8) = 2600. Road B costs 1300 * (1 + 2 * 0.1)
= 1560. B has the lower cost despite its extra 300 metres. With F = 0,
A wins on distance. The multiplier 2 is a teaching example.

The default layer is water. Try wetland or stream separately. Matching uses
(u, v, key) and checks length, uniqueness and coverage. The command rejects
a layer with missing scores, including hotspot with the current review list.
At factor zero changed_costs should be zero for a complete layer. A positive
count measures changed edge weights only. The command never selects a path.

A mapped bridge crossing can give a proximity of 1. A high score says
nothing about water depth or road passability. These settings are uncalibrated.
No rainfall, terrain, live alerts, application routing changes or predictions
are included. Keep this experiment separate from navigation decisions.

Map data © OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
