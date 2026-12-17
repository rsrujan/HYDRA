# Historical site proximity

Run these commands from the repository root.

    python -m backend.engine.hotspot_proximity --demo
    python -m backend.engine.hotspot_proximity
    python -m backend.engine.hotspot_proximity --features D:\HYDRA-live-features.csv --csv D:\HYDRA-proximity.csv

The first command puts one synthetic site 200 projected metres east of
the first sample on the bundled route. The second uses that same route
with reviewed sites only. The third accepts a validated 25-column HYDRA
export. Output is a separate CSV and an existing file is never overwritten.
Keep it paired with its original route export. Sample indices repeat across routes.

## How to review

Copy data/history/hotspot_reviews.csv outside the repository. Keep one row
per serial from data/history/ghmc_sites.csv. Use pending or rejected for
unresolved sites. Only mark a point verified after checking independent
evidence locating the specific historical waterlogging point. Record decimal
WGS84 latitude and longitude, a traceable evidence reference and reviewer
alias. Pass the copy using --reviews PATH. The program checks format and
Madhapur bounds. It cannot authenticate a reviewer or their evidence.

A nearby building, name match, or road midpoint is insufficient. Leave long
corridors pending if there is no evidence for a precise point. Verification
here concerns location only. No road observation or flood label is created.

## Reading the output

Coordinates use UTM zone 44N (EPSG:32644) for straight-line distances.
For each sample d is the nearest reviewed point distance in metres. Ties go
to the lowest serial. The score is exp(-d / scale), with the experimental
scale set by --decay-m (default 200 metres). At one scale length the score
is about 0.368. The formula uses unrounded distance. It ignores barriers,
drainage and differences in elevation. This is not a flood probability.

With zero reviewed points, distances and scores are null in JSON and blank
in CSV. With partial coverage the nearest known point may be farther than
an unreviewed one. Neither case indicates road safety. Routing is unchanged.
