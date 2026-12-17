# HYDRA route feature export

Run from the repository root with the environment active. Omit the CSV option for a preview.
The exporter refuses to overwrite existing files. Keep generated files outside the repository.

    python -m backend.engine.route_features --demo --csv ../hydra-demo.csv
    python -m backend.engine.route_features --csv ../hydra-live.csv

Demo mode replays a recorded default shortest route and the dry area estimate ending
16 December 2026 at 22:00 IST. It makes no provider calls. Live mode samples the default
shortest route, sends its sample coordinates to Open-Meteo for elevation, then requests
a single recent area rainfall estimate. A provider failure stops the export.

## Reading a row

- Each sample_index is zero-based within one snapshot. distance_m measures projected
  distance from the first snapped point. The coordinates are WGS84 degrees.
- elevation_m comes from Copernicus GLO-90 via Open-Meteo. incoming_grade_pct uses the
  preceding sample and is blank at the start. Grade depends on travel direction.
- is_low_point and relative_depth_m are blank for unbounded ends, including terminal
  plateaus. Interior non-minima get zero. low_point_id groups equal bottom samples
  within this route only. Depth is relative to the lower adjacent sample.
- distance_to_water_m, distance_to_wetland_m and distance_to_stream_m use projected
  EPSG:32644 distances from each point to the nearest mapped feature of that type.
  Missing types are blank. Zero means contact with mapped geometry. The minimum
  over sampled points may exceed the minimum over the continuous route.
- rain_end_ist identifies the last completed hour in Asia/Kolkata. rain_area_lat
  and rain_area_lon are the requested area location. Every row shares the same
  3, 6 and 24 hour totals and mean intensities. Missing windows and the corresponding
  experimental_exposure are blank. Exposure uses uncalibrated weights.
- flood_label is blank for every row. Only independently verified, time-matched
  observations can supply a label. Never use an absent report as a negative label.
  These 18 demo rows represent one trip. Keep demo data out of model evaluation.
  Group future observations by location and storm to avoid leakage across splits.

No route scores change. Municipal drainage capacity and actual water depth remain unknown.

Sources: © OpenStreetMap contributors (ODbL, https://www.openstreetmap.org/copyright),
Copernicus GLO-90 via https://open-meteo.com/en/docs/elevation-api and Open-Meteo
hourly rainfall estimates. Keep attribution with exported data.
