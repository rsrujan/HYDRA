# Reviewing road conditions

Run `python -m backend.engine.road_observations` to audit the public register.
To review private observations, copy the header into a CSV outside the repo
and pass its path as the first argument. The command prints JSON locally.
It never updates routing, training data or the source CSV.

## First lead

[The Munsif Daily report](https://munsifdaily.com/midnight-unseasonal-rain-submerges-underpasses/)
published March 22, 2025 describes waterlogging and pump operations at Ayyappa
Society Underpass. OBS-001 records the reported condition only. The publication
and cleanup times cannot establish an exact observation minute. The directed
edge spans about 611 m and combines three ways. Leave the coordinates and time
blank. Treat this as potentially related to HYD-001, not an independent storm.

## Review workflow

1. Give each observation a unique id, exact mapped road name, source_type
   (press, camera, field or official) and stable evidence_ref (public URL or
   private archive ID). Keep private material and personal details out of Git.
2. Record condition as flooded, dry or unknown. Use pending until a person
   checks the original evidence. Use rejected for unreliable evidence.
3. Require a direct view or explicit record of the carriageway at the point
   and time. Confirm the historical road alignment, carriageway, level,
   coordinate precision and timezone. A passable road can still have water.
   Silence, rainfall, a hotspot list or a cleanup time cannot establish dry.
4. For direct evidence record observed_ist as YYYY-MM-DDTHH:MM+05:30,
   decimal latitude and longitude, reviewer alias and review verified.
   Keep press leads pending or rejected. Enter any independent observation
   separately. Never guess coordinates or a minute to satisfy the checker.
5. Review the JSON. A verified flooded observation maps to 1 and a verified
   dry observation to 0. Pending and rejected observations remain null.
   Resolve duplicate edge/minute entries manually. Retain an evidence trail.

The 15 m tolerance is a provisional screening choice. The checker requires
one directed segment with the given name within that distance. It can reject
two-way roads and cannot distinguish all stacked roads. It checks structure
and consistency only. It cannot verify source authenticity or reviewer claims.
Labels refer to the observed point and time only. No automatic joins to the
historical rainfall or route feature tables are performed.

Map data © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright
