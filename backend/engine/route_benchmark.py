"""Run only as a standalone process. Uses a private loopback server and temporary state."""
import argparse
import json
import math
import os
import platform
import statistics
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from unittest.mock import patch

import uvicorn

from backend.api import main
from . import hazard_manager, segment_cache

BASE = "/routes"
ENV = "/routes/environmental"
TRIP = dict(start_latitude=17.4483, start_longitude=78.3915,
            destination_latitude=17.455, destination_longitude=78.4)


def summarize(samples, seconds):
    times = sorted(ms for status, ms in samples if status == "ok")
    errors = Counter(s for s, _ in samples if s != "ok")
    latency = None
    if times:
        latency = {f"p{p}": round(times[math.ceil(len(times) * p / 100) - 1], 3)
                   for p in (50, 95, 99)}
        latency["mean"] = round(statistics.fmean(times), 3)
    return dict(attempts=len(samples), successful=len(times), errors=dict(errors),
                error_pct=round(100 * sum(errors.values()) / len(samples), 3),
                successful_rps=round(len(times) / seconds, 3),
                elapsed_s=round(seconds, 4), latency_ms=latency)


@contextmanager
def isolated_server():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        load = segment_cache.load
        with patch.dict(os.environ, HYDRA_DB=str(root / "reports.sqlite3")), \
                patch.object(hazard_manager, "HAZARD_FILE", root / "empty.csv"), \
                patch.object(segment_cache, "load", lambda: load(root / "cache")):
            server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=0,
                                                   log_level="error", access_log=False))
            worker = threading.Thread(target=server.run, daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 120
                while not server.started:
                    if not worker.is_alive() or time.monotonic() > deadline:
                        raise RuntimeError("Benchmark server failed to start")
                    time.sleep(0.05)
                yield server.servers[0].sockets[0].getsockname()[1]
            finally:
                server.should_exit = True
                worker.join()


def post(conn, path, payload):
    conn.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
    response = conn.getresponse()
    raw = response.read()
    if response.status != 200:
        raise ValueError(f"HTTP {response.status}")
    return json.loads(raw)


def verify(data, path, reference):
    if path == BASE:
        if data["active_reports"] != 1:
            raise ValueError("report count")
        routes = [data[k + "_route"] for k in ("shortest", "risk_aware")]
    else:
        routes = [data["routes"][k] for k in ("shortest", "risk_aware", "environmental")]
        if (data["report_count"] != 1 or data["factor"] != 5 or data["layer"] != "water"
                or not data["experimental"] or data["affects_routing"]):
            raise ValueError("scenario mismatch")
        for route in routes:
            baseline = route["length_m"] * (1 + 3 * route["average_report_score"])
            combined = baseline + 5 * route["length_m"] * route["average_proximity"]
            if not (math.isclose(route["baseline_cost"], baseline)
                    and math.isclose(route["combined_cost"], combined)):
                raise ValueError("cost mismatch")
        for i, key in enumerate(("length_m", "baseline_cost", "combined_cost")):
            values = [r[key] for r in routes]
            if not all(math.isfinite(v) and v > 0 for v in values) or values[i] > min(values) + 1e-6:
                raise ValueError("objective mismatch")
    for response, expected in zip(routes, reference, strict=True):
        if response["coordinates"] != expected:
            raise ValueError("geometry mismatch")


def batch(port, path, count, workers, reference):
    payload = TRIP if path == BASE else dict(TRIP, factor=5, layer="water")

    def run(n):
        conn = HTTPConnection("127.0.0.1", port, timeout=60)
        samples = []
        try:
            for _ in range(n):
                start = time.perf_counter()
                try:
                    result = post(conn, path, payload)
                    elapsed = time.perf_counter() - start
                    verify(result, path, reference)
                    samples.append(("ok", 1000 * elapsed))
                except (OSError, HTTPException, KeyError, TypeError, ValueError) as exc:
                    conn.close()
                    samples.append((str(exc) if type(exc) is ValueError else type(exc).__name__, 0))
        finally:
            conn.close()
        return samples

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        groups = list(pool.map(run, [count // workers + int(i < count % workers)
                                     for i in range(workers)]))
    return summarize([s for group in groups for s in group], time.perf_counter() - start)


def benchmark(count, workers):
    if not 1 <= workers <= 8 or not workers <= count <= 1000:
        raise ValueError("Choose 1–8 workers and workers <= requests <= 1000")
    with isolated_server() as port:
        conn = HTTPConnection("127.0.0.1", port, timeout=120)
        try:
            post(conn, "/hazards", dict(latitude=17.4496259, longitude=78.3958652,
                                        radius=110, severity=0.95))
            base = post(conn, BASE, TRIP)
            start = time.perf_counter()
            zero = post(conn, ENV, dict(TRIP, factor=0))
            cold = round(1000 * (time.perf_counter() - start), 3)
            warm = post(conn, ENV, dict(TRIP, factor=5))
        finally:
            conn.close()
        pair = [base[k + "_route"]["coordinates"] for k in ("shortest", "risk_aware")]
        third = warm["routes"]["environmental"]["coordinates"]
        if (not zero["same_as_risk_aware"] or zero["routes"]["environmental"]["coordinates"] != pair[1]
                or pair[0] == pair[1] or third == pair[1] or not third):
            raise ValueError("Unexpected route geometry in the Madhapur fixture")
        verify(warm, ENV, pair + [third])
        results = []
        for n in sorted({1, workers}):
            for path, reference in [(BASE, pair), (ENV, pair + [third])]:
                row = batch(port, path, count, n, reference)
                results.append(dict(endpoint=path, workers=n, **row))
        try:
            import psutil
        except ImportError:
            rss = None
        else:
            rss = round(psutil.Process().memory_info().rss / 2**20, 2)
        return dict(local_only=True, synthetic_reports=1, python=platform.python_version(),
                    os=platform.system(), first_environmental_ms=cold,
                    end_process_rss_mib=rss, batches=results)


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=20)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    try:
        if args.json and args.json.exists():
            parser.error("Output already exists. Choose a new file.")
        report = benchmark(args.requests, args.workers)
        text = json.dumps(report, indent=2)
        if args.json:
            with args.json.open("x", encoding="utf-8") as stream:
                stream.write(text + "\n")
        print(text)
    except (OSError, HTTPException, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    if any(row["errors"] for row in report["batches"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main_cli()
