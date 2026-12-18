# Optional weather backup for the public demo

Open-Meteo remains the primary provider. Set WEATHERAPI_KEY only in the server
environment. On Render select hydra-madhapur, Environment, Add variable and
Save only before deploying the new commit. Leave the key unset to disable
the backup. Keep it out of Git, client JavaScript, URL screenshots and logs.
Keep HTTP client debug tracing off because WeatherAPI authenticates by query
parameter. Only the fixed Madhapur area coordinates are sent to WeatherAPI.

## Data contract

The dashboard requests /weather?display_backup=true and
/rainfall?display_backup=true. The default endpoints retain the original
Open-Meteo contract. A primary failure can still appear in logs when the
dashboard successfully uses the backup. Look at the final HTTP status and
the source shown on each panel.

* Current estimates use WeatherAPI.com current.json. Backup responses set
  fallback=true. Rain, showers, interval and elevation are unavailable.
* The precipitation panel uses history.json for the relevant IST dates.
  It sums precip_mm for the 3, 6 or 24 hourly timestamps before the current
  hour. At 02:30 the three labels are 23:00, 00:00 and 01:00. The response
  identifies the last label. These are provider-labelled precipitation
  totals. They cannot establish an equivalent Open-Meteo rain-plus-showers
  interval. No rainfall exposure or Factors score uses these values.
* Missing hours invalidate the affected totals. If the latest three labels
  are incomplete the panel stays unavailable. A provider may delay publication
  or restrict the accessible dates. The API never fills these gaps with zeros.
* The backup caches each successful request for five minutes per process.
  Failed requests pause for a minute. Authentication, quota and rate-limit
  failures pause both backup panels for at least five minutes. The browser
  checks the primary again on refresh. Routing stays independent.

## Verification

Run python -m pytest -q and python tests/browser.py with Chromium installed.
Tests simulate provider responses. On Render check the source, IST timestamp,
missing fields and route calculation. Verify real account access separately.
Avoid deliberately exhausting a provider quota to test failover.

Provider references

- https://www.weatherapi.com/docs/realtime-api/
- https://www.weatherapi.com/docs/history-api/
- https://www.weatherapi.com/pricing
