# Environmental routing performance

The API keeps validated static segment data in each worker's memory. It
still checks the source SHA-256 fingerprint on every comparison. A changed
fingerprint triggers the usual disk cache read or rebuild. If that fails,
the endpoint reports an error instead of returning outdated results.

## What happens during a request

1. Check the source fingerprint outside the lock. A lock protects first
   load, refresh and initial preparation of each requested layer.
2. Verify the entire layer against the graph once, including all parallel
   edge keys, lengths, missing values and proximity ranges. Keep a read-only
   lookup of length, report index and proximity per directed edge.
3. Fetch current reports for this request. Allocate fresh report scores
   and an empty dictionary. When the graph search asks for an edge,
   compute its costs once and reuse them within that comparison.
4. Release those request-specific costs at the end. Neither reports nor
   complete route responses are cached. The CLI keeps the original eager
   calculation as a reference for testing.

For example, changing sensitivity from 2 to 5 reuses the same water
distances. It computes new penalties. A report expiring between requests
can still change the selected route.

## Operational limits

The first request builds the layer. Each worker uses additional RAM and
each first layer preparation adds latency. Files are still hashed on warm
requests. The disk cache is a disposable derivative. Editing or deleting
that file alone will not invalidate a running worker's prepared data.
Restart workers after changing code, graph snapshots or dependencies.
The router itself loads its graph at startup. Never swap the graph underneath
a running process. Deploy a consistent snapshot and restart.

## Verification

Run python -m pytest -q and use the same benchmark settings as before.

```powershell
python -m backend.engine.route_benchmark --requests 100 --workers 4 --json D:\HYDRA-benchmark-optimized.json
```

Use a fresh output name for each measurement. Compare the same endpoint
and worker count across runs on one machine. Watch error rate, P95 latency,
throughput, first request time and memory. No minimum speedup is assumed.
Run several trials before using results in a public performance claim.
These tests assess route computation, not flood prediction accuracy.
