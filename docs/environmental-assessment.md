# Experimental environmental assessment

Run from the repository root. Both commands work offline.

    python -m backend.engine.environmental_assessment --demo
    python -m backend.engine.environmental_assessment --features D:\HYDRA-live-features.csv --csv D:\HYDRA-assessment.csv

The second command validates a saved 25-column feature export. It uses the
weather snapshot in that file. It does not refresh the weather. Choose a new
output filename each time. Pass --reviews PATH for an alternative reviewed
hotspot register. Proximity is recomputed for the same rows to avoid joining
the wrong trip. No synthetic hotspot is injected into either mode.

## Worked example

With rainfall 0.8 and terrain 0.6, missing both water and hotspot, the numerator
is 0.4 * 0.8 + 0.3 * 0.6 = 0.50. The available weight is 0.4 + 0.3 = 0.70.
Dividing gives 0.714286. A measured zero contributes zero to the numerator
but its weight remains in the denominator. With no inputs the score is blank.

| Component | Weight | Input normalized to 0–1 |
| --- | --- | --- |
| Rainfall | 0.4 | Existing experimental area rainfall exposure |
| Terrain | 0.3 | Relative depression depth in metres divided by 3, capped at 1 |
| Water | 0.2 | exp(-distance_to_water_m / 200) |
| Hotspot | 0.1 | exp(-distance to nearest reviewed site in metres / 200) |

These are illustrative choices without calibration. The water component
uses only mapped water bodies. Terrain depth measures local relief along the
route. Adding grade, elevation and rainfall windows separately could count
related information multiple times. The area rainfall value is shared across
samples. Site coverage and map completeness vary.

Inspect missing and available_weight before comparing rows. A larger weight
means more inputs were present, not higher statistical confidence. Comparing
different sets of inputs may mislead. A score can remain positive in dry
weather. No score represents a flood probability, measured water level or
safety rating. The results are excluded from routing and generate no labels.
