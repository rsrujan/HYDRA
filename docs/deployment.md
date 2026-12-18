# HYDRA | Local deployment rehearsal

This profile runs one read-only demonstration on localhost. It does not
publish the app, create cloud resources or change Git branches. Keep the
experimental route disclaimer visible.

## Windows PowerShell

Use Docker Desktop with Linux containers and Docker Compose v2. Stop the
development server with Ctrl+C if it occupies port 8001. From D:\HYDRA run

```powershell
docker compose config --quiet
docker compose up --build --detach --wait --wait-timeout 180
docker compose ps
python tests/deployment_smoke.py
Invoke-RestMethod http://127.0.0.1:8001/health
docker compose logs --tail 30 hydra
```

Open http://127.0.0.1:8001 and refresh with Ctrl+F5. The report button
should be hidden. The three-route comparison remains opt-in. Weather and
terrain calls may use Open-Meteo. The smoke test uses only local data and
checks the read-only health flag before trying a blocked submission.

Stop the rehearsal with `docker compose down`. Keep the named volume.
The database and worker's derived cache live in /state. The initial seed
is imported only when SQLite is initialized. This volume is separate from
your Windows development database. Stop HYDRA before backing up the volume.
To roll back, rebuild from the previous tested revision with compatible data.

## Configuration

| Setting | Local Python default | Container default |
| --- | --- | --- |
| HYDRA_REPORT_WRITES | 1 | 0 |
| HYDRA_LIMITS | 0 | 1 |
| HYDRA_DOCS | 1 | 0 |
| HYDRA_LOG_FILE | unset | unset |
| HYDRA_DB | project SQLite file | /state/hydra.sqlite3 |

Use the container profile for the demo. Keep writes disabled for public
use until moderation and authorization exist. The image runs as UID 10001
with a writable state volume. Compose adds a read-only root filesystem,
temporary storage, dropped capabilities and a loopback port binding.
The app uses one Uvicorn worker. The health check exercises the graph and
report database. It does not check external providers or warm the cache.

## Logs and metrics

Request events are JSON lines on stderr. Each contains a UTC timestamp,
route template or generic label, method, status, duration_ms, error type
when applicable, and request_id matching X-Request-ID. Request bodies,
coordinates, raw URLs, client addresses and credentials are excluded from
these events. The container disables Uvicorn access logs. Other libraries,
proxies and hosting platforms have separate logging policies.

For optional rotating logs during local development, run in PowerShell

```powershell
$env:HYDRA_LOG_FILE = "D:\HYDRA-logs\requests.log"
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8001 --no-access-log
```

The file rotates at 5 MiB with three backups. Use one writer per file.
Keep the directory private and outside the repository. Stop the server and
run `Remove-Item Env:HYDRA_LOG_FILE` to restore console-only logging.
Compose rotates container logs separately. Inspect status, duration and
request IDs for slow or failed requests. No hosted dashboards or alerts
are provisioned.

## Limits and deployment boundaries

The container allows 60 ordinary POSTs, 5 report attempts and 240 other
requests per peer address per rolling minute. /health is exempt. POST
bodies are capped at 16 KiB in both profiles. A 429 includes Retry-After.
These limits are per process, in memory, and reset at restart. The container
ignores forwarding headers. Behind a proxy multiple users may share one
quota. Review proxy trust, distributed limits, TLS, authentication, data
retention, backups, health monitoring and provider terms before going public.

The Container smoke test workflow builds and starts Compose on GitHub
Actions for pushes and pull requests. It does not push images or deploy.
Check the workflow run on development before treating Docker as verified.
