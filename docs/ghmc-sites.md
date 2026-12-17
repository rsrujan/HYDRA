# Madhapur waterlogging leads

Run `python -m backend.engine.ghmc_sites` offline. Add
`--csv D:\HYDRA-ghmc-review.csv` for a new file. Existing files are protected.

## Source and limits

[GHMC Cyberabad waterlogging list](https://www.ghmc.gov.in/Monsoon_Action/32cyd.pdf)
covers 2016 and bears the date 12 June 2017. We manually summarized entries
17–22 under Madhapur Traffic P.S. and omitted contact details. The serial
numbers identify source rows. The year describes the inventory. No date
or time of a specific observation is inferred.

The tool searches local OpenStreetMap name tags, ignoring case and extra
spaces. Each search term is independent. Exact means the entire name matches
a search term. Partial means it contains that term as whole words. None means
the term was absent. A site counts once if any term matches. OSM objects
can be buildings, roads, stops or landmarks outside routing coverage.
The snapshot may differ from the 2016 map. No distances are computed.

For 21 and 22 we also search spelling variants. These are hypotheses.
For 19 the fuel station still needs identification. Do not equate this entry
with the later Ayyappa Society Underpass report. To inspect an object, use
https://www.openstreetmap.org/ followed by its osm_type, a slash and osm_id.

## Evidence needed next

Seek timestamped observations for each carriageway, including independent
dry observations. Record the original evidence using the road observation
workflow. Keep ambiguous sites pending. Never turn these rows into training
examples or automatically penalize nearby roads.

Other leads screened for this task include the [NRSC Meerpet map](https://bhuvan-app1.nrsc.gov.in/disaster/usrtasks/flood/doc/Hyd_Meerpet.pdf),
the [India Flood Inventory](https://github.com/hydrosenselab/India-Flood-Inventory)
and [roadway images](https://www.kaggle.com/saurabhshahane/roadway-flooding-image-dataset/code).
The first covers another area. We did not establish timed Madhapur road
observations in the other two sources.

Map data © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright
