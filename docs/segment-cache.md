# Static segment cache

Run twice from the project root with the virtual environment active.

```powershell
python -m backend.engine.segment_cache
python -m backend.engine.segment_cache
```

The command builds from the repository's graph, OSM snapshot, GHMC site list
and hotspot reviews. It leaves your previous CSV exports alone. The default
file is ~/.hydra/cache/segment-scores-v1.json in your user profile. Use a private
directory. The cache is disposable and should stay outside version control.
The optional --cache-dir argument selects a directory dedicated to this cache.

| Status | What happened |
| --- | --- |
| miss | No file existed. HYDRA built and saved scores. |
| hit | The inputs and checksum matched. HYDRA loaded saved scores. |
| stale | The fingerprint changed or the record format was unexpected. HYDRA rebuilt. |
| corrupt | JSON or checksum validation failed. HYDRA rebuilt. |
| refresh | You requested a rebuild with --refresh. |

The fingerprint is a SHA-256 digest of the data inputs, relevant Python
modules, decay scale, cache version and selected geospatial package versions.
After code or dependency updates, restart Python. Use --refresh after changes
to other runtime components. Changing an exported CSV has no effect.

A build reuses the Stage 2 and 3 pipeline via a temporary CSV. Before saving,
HYDRA checks the inputs again. If they changed, retry the command. Saving
uses a temporary file in the destination directory and an atomic replacement.
Concurrent cold starts may duplicate work. A checksum detects accidental
damage. It cannot authenticate a file supplied by someone else.

For Python callers, load() returns (rows, status). Call once per snapshot
when preparing a graph. Even a hit reads files and parses JSON. The reported
elapsed_seconds excludes Python startup and module imports.

Only the four static proximity columns and their underlying segment records
are cached. Missing hotspot scores remain null. Weather, rainfall, reports,
routing decisions and user journeys are outside this cache. No API or route
uses it yet. A proximity score cannot establish flooding or road safety.

Map data © OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
