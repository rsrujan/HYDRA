# Offline segment proximity scores

Use the original CSV from segment_features. Keep the header and column order.
The command works offline. Omit --csv for a summary or use a new output path.

```powershell
python -m backend.engine.segment_scores --segments D:\HYDRA-segments.csv --csv D:\HYDRA-segment-scores.csv
```

Each row keeps its directed edge identity (u, v, key) and source measurements.
For water, wetland, stream and reviewed hotspot distances separately, calculate

    proximity = exp(-distance_m / 200)

The 200 m scale comes from environmental_assessment. Each additional 200 m
multiplies proximity by about 0.368. This experimental scale has no calibrated
relationship to flooding. Scores are rounded to six decimal places.

| Gap | Proximity |
| --- | --- |
| blank | blank |
| 0 m | 1.000000 |
| 100 m | 0.606531 |
| 200 m | 0.367879 |
| 600 m | 0.049787 |

A blank means there was no distance measurement. A zero distance can arise
at a mapped crossing, including a bridge. A very small score can round to zero.
The summary counts available measurements, including zeros.

The four columns are independent. There is no combined weight for streams
and wetlands. Rainfall, terrain, route costs and flood labels are unchanged.
Always compare the same column across edges from the same snapshot.
Validation covers the CSV structure, edge uniqueness and numeric inputs.
It cannot detect omitted edges without the original graph. Check the count
against the Stage 2 export before using the results.

Map data © OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
Keep this attribution with any shared export.
