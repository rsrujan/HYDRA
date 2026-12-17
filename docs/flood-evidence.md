# Historical reports for review

Run `python -m backend.engine.flood_evidence` from the repository root.
The command reads data/history/flood_evidence.csv and the local OpenStreetMap
snapshot offline. It prints a summary and writes nothing.

Each row records one article and area. Counts describe reports, not independent
flood events. Dates are inclusive local calendar dates in India. The article
date is the publication or displayed update date. Event dates are inferred
from the weekdays in the linked articles. They describe the period discussed,
not the duration of flooding.

* HYD-001 covers Friday night through Saturday morning, March 21–22, 2025.
* HYD-002 covers Friday evening, July 18, 2025.
* HYD-003 covers Saturday, September 27, 2025.

The audit checks fields, date ordering, HTTPS source structure and duplicates.
It compares area text with complete name or address tag values ignoring case.
A match can refer to an address unrelated to the incident. An empty match
does not rule out flooding. The audit does not verify the linked articles.

## Before assigning any training labels

Keep this file separate from feature exports. Record independently verified
observations in a separate dataset with road segment, observation time and
timezone, source, location uncertainty and reviewer decision. Require explicit
evidence of flooding for 1 and explicit evidence of dry conditions for 0.
Leave unknown conditions blank. Traffic delays or nearby water alone cannot
establish either condition.

Reconstruct rainfall available at the observation time and check that road
geometry matches the historical location. Never copy a 2025 report onto the
December 2026 demo or live rows. Keep observations from the same storm
together when splitting data for evaluation.

Map data © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright
