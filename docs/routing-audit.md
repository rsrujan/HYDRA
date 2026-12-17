# Replaying a routing decision

Run `python -m backend.engine.routing_audit` in a separate terminal process.
The command uses the bundled Madhapur road graph, the default trip and a
temporary SQLite database. It creates one synthetic report of severity 0.95
and radius 110 m, active for 24 hours. The simulated clock is passed to the
report reader. No network or changes to the system clock are needed.
Do not call the audit from a server process because its temporary database
settings are process-wide.

## Interpretation

The shortest route minimizes length. The alternative minimizes the sum of
edge lengths multiplied by (1 + 3 times the edge score). To compare fairly,
the audit recomputes this objective for both routes using the same factor
and each route's distance-weighted average score. Weighted cost is a ranking
quantity, not an ETA. Extra distance is calculated before rounding.

At 12 hours the original severity halves to 0.475. In the current snapshot
the detour still wins just before expiry. The shorter route has a score of
about 0.0468, which adds about 238 weighted units to its 1696 m length.
That exceeds the detour's extra 131 m. At exactly 24 hours the report is
excluded and both routes coincide. Zero means no modeled exposure to the
active report. Actual road conditions remain unknown.

Run `python -m pytest tests/test_routing_audit.py -q` for the assertions.
This is a regression check for one trip and one synthetic hazard. It does
not validate flood predictions, terrain scores, real travel times or safety.
