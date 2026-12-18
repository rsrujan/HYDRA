# Offline road segment measurements

Run from the HYDRA project root in your activated environment.

```powershell
python -m backend.engine.segment_features
python -m backend.engine.segment_features --csv D:\HYDRA-segments.csv
```

The first command prints a summary. The second also writes one row per directed
edge to a new file. Choose another name if the file already exists.
Use --reviews PATH to supply a different review file in the existing hotspot format.

## Reading a row

- u and v identify the start and end nodes. key separates parallel edges.
  Use all three within the same graph snapshot. Reverse directions count separately
  when present. The map display can hide this distinction.
- length_m is the original routing length. osm_way_ids lists the source ways
  separated by a vertical bar. A single way can contribute to multiple edges.
- distance_to_water_m, distance_to_wetland_m, distance_to_stream_m and
  distance_to_hotspot_m measure the smallest planar gap from anywhere on the
  edge to a mapped feature in that category. Distances use UTM zone 44N
  (EPSG 32644) and are rounded to three decimals for export. The source data
  does not have millimetre accuracy.

For example, a point 10 m to the side of the midpoint of a straight 100 m
road has a gap of 10 m. Measuring only from either endpoint would give about
51 m. A spatial index finds the nearest geometry for each category.

A blank cell (null in JSON) means no features were available in that category.
Only reviewed sites accepted by the hotspot validator are included. A zero
means geometries touch, intersect or are within rounding distance. A bridge
can cross water in the map while the road surface lies above it.

Coverage is limited to the local snapshot. A closer feature may exist outside
its boundary. These measurements do not establish flood conditions, water depth
or road safety. This command creates no labels or scores, makes no weather or
terrain requests and leaves both existing route choices unchanged.

Map data © OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
Keep this attribution with any shared export.
