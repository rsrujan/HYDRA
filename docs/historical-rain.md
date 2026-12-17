# Historical rainfall for incident review

Run from the repository root with Internet access.

    python -m backend.engine.historical_rain --csv historical-rain.csv

Choose a new filename each time or omit --csv for a summary. The command reads
the historical evidence register and makes one archive request per report.
An invalid response stops the export. Missing hours leave affected totals blank.
The summary counts complete windows only.

HYDRA uses one Madhapur area reference (17.4483, 78.3915) for all reports,
including Ayyappa Society. The CSV records the returned grid location. Area
names come from the reports. The archive uses its default model selection,
so keep a copy of each export for reproducibility.

The Open-Meteo archive rain field includes showers. Each UTC hour represents
the preceding hour and ends at minute 30 in IST. For example, the 3-hour total
ending at 10:30 IST adds the amounts ending at 08:30, 09:30 and 10:30.
Each local calendar date contributes 24 window ends, from 00:30 to 23:30.
The first windows include rain from before the report date.

A maximum can occur after the reported incident. These ranges describe the
calendar dates only. Never use the daily peak as a pre-incident predictor.
Archive data may also include revisions unavailable in real time. Do not use
these rows as road observations, flood labels or route costs.

Data and variable definitions from [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api).
