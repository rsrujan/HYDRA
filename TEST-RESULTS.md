# HYDRA 2.0 verification • 16 December 2026

The application was exercised from an extracted release on Linux with Python 3.12.16 and Chromium 158 through Playwright. The original Windows project was left untouched. Both the road graph and OSM ways came from the uploaded project. All new test reports went to temporary databases.

## Test outcome

| Check | Outcome |
| --- | --- |
| Python suite | 20 passed in 9.03 s. Two dependency deprecation warnings from AnyIO and Starlette TestClient |
| Chromium with real local FastAPI and SQLite | Passed at 1440 × 1000 and 390 × 844 |
| Offline road layer | Loaded locally, no external basemap required |
| Folium comparison and shortest route exports | Both HTML files generated |
| Requirements | pip resolved the pinned direct dependencies on Linux |
| Windows launcher, Docker image, hosted CI | Included, untested on those platforms |

The suite covers migration and restart initialization, expiry boundaries, time decay, road filtering, health, invalid submissions, disconnected routes, identical junctions, unsupported locations, simultaneous writes, concurrent risk calculations and repeatable simulation setup. The browser selected a map point, rejected zero radius and an out-of-area location, submitted a manual report and checked automatic route and marker updates. A second submission at phone width simulated a failed feed read after a real save. Refresh recovered both reports without repeating the POST.

## Default journey under controlled conditions

| Scenario | Shortest | Alternative | Shortest score | Alternative score |
| --- | ---: | ---: | ---: | ---: |
| No active reports | 1,696.46 m | 1,696.46 m | 0.000 | 0.000 |
| One new manual test report | 1,696.46 m | 1,827.40 m | 0.187 | 0.000 |

The test used 17.4496259 N, 78.3958652 E, severity 0.95, radius 110 m and 24 hours to expiry. The alternative adds about 131 m. Its zero score only describes the supplied report. Scores decay over time and may differ with other active reports. Renewing both demo reports creates a different scenario.

The original unfiltered engine returned 1,635.78 m for the shortest trip. After applying vehicle access filters, the trip changed. The revised network contains 5,182 directed edges, down from 6,859. The new engine also uses distance to the closest point along the edge in place of its midpoint. The two versions' score magnitudes should not be compared as measures of accuracy.

## Limits

No field validation, live flood data, turn-by-turn instructions, load-capacity benchmark or public deployment was performed. Chromium viewport checks do not replace physical-device testing. Time-dependent expiry was verified in storage with a controlled clock. The browser test did not wait for a 24-hour report to expire.

See [desktop](docs/dashboard.png) and [mobile](docs/mobile.png) screenshots from the test run.
