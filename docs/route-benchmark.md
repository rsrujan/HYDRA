# Stage 9 | Local routing benchmark

Run from the repository root in a development environment. Use a separate
process because the benchmark temporarily redirects application state.

```powershell
python -m backend.engine.route_benchmark --requests 20 --workers 4
python -m backend.engine.route_benchmark --requests 100 --workers 4 --json D:\HYDRA-benchmark.json
```

The second command needs an unused output filename. For optional memory
reporting, install psutil in this environment with python -m pip install psutil.
Without it the RSS field is null and the other measurements still work.

## Scenario

The command starts a single Uvicorn process with a server thread on an
automatically assigned loopback port. It uses a temporary SQLite database
and segment cache. Leave your regular server alone. Setup inserts one
synthetic report using the hazard endpoint. No external weather calls occur.

The fixed Madhapur trip must yield distinct shortest and report-aware paths.
The environmental path must match the report-aware path at factor zero and
differ at water factor five. Update these fixture expectations deliberately
if the graph or the penalty model changes. Timed responses are compared
with the initial route coordinates. For environmental comparisons the
command checks the cost formulas and which route minimizes each objective.
Real report decay remains enabled. This tests software consistency, not
flood safety or the accuracy of the experimental penalties.

## Measurements

- first_environmental_ms times the initial factor-zero request including
  a cold segment cache build. Server startup is excluded.
- Each endpoint runs at one client and then the requested concurrency.
  Requests are divided among clients. With 20 requests and 4 clients,
  four batches produce 80 measured requests plus setup. Each client sends
  its next request after the last response, reusing its HTTP connection.
- latency_ms measures successful requests through HTTP response decoding.
  Validation follows timing. Sort successful durations from smallest to
  largest. P95 selects rank ceil(0.95 × count), starting at 1. With 20
  successes this is the 19th duration. P99 is the maximum at that size.
- successful_rps divides validated successes by total batch seconds,
  including validation and worker overhead. error_pct counts failed or
  invalid responses as a percentage of all attempts. Failures cause a
  nonzero exit. If setup fails there is no completed benchmark report.
- end_process_rss_mib is one final resident memory sample for the client
  and server together. It does not measure peak or server-only memory.

Close competing workloads, use the same machine and run several repetitions.
Use 100 or more requests per batch to start examining P99. A single run
on one trip gives limited evidence about production capacity. Keep timing
thresholds out of unit tests until repeatable baselines exist. Run the
browser test separately for UI behaviour.
