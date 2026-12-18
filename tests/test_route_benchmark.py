import os

import pytest

from backend.engine import route_benchmark as bench


def test_nearest_rank():
    report = bench.summarize([("ok", i) for i in range(100, 0, -1)], 2)
    assert report["latency_ms"] == {"p50": 50, "p95": 95, "p99": 99, "mean": 50.5}
    assert report["successful_rps"] == 50


def test_failed_latency_excluded():
    report = bench.summarize([("ok", 40), ("HTTP 503", 0)], 1)
    assert report["latency_ms"]["mean"] == 40
    assert report["errors"] == {"HTTP 503": 1}
    assert report["error_pct"] == 50
    assert report["successful_rps"] == 1


def test_no_successes():
    assert bench.summarize([("timeout", 0)], 1)["latency_ms"] is None


@pytest.mark.parametrize("count,workers", [(0, 1), (10, 0), (10, 9), (2, 4), (1001, 1)])
def test_limits(count, workers):
    with pytest.raises(ValueError):
        bench.benchmark(count, workers)


def test_geometry_mismatch():
    data = dict(active_reports=1, shortest_route=dict(coordinates=[1]),
                risk_aware_route=dict(coordinates=[2]))
    with pytest.raises(ValueError, match="geometry"):
        bench.verify(data, bench.BASE, [[1], [3]])


def test_cost_mismatch():
    route = dict(length_m=100, baseline_cost=100, combined_cost=100,
                 average_report_score=0, average_proximity=0.5, coordinates=[1])
    data = dict(report_count=1, factor=5, layer="water", experimental=True,
                affects_routing=False, routes=dict(shortest=route, risk_aware=route,
                                                    environmental=route))
    with pytest.raises(ValueError, match="cost"):
        bench.verify(data, bench.ENV, [[1]] * 3)


def test_local_smoke(tmp_path, monkeypatch):
    db = tmp_path / "original.sqlite3"
    db.write_bytes(b"unchanged")
    monkeypatch.setenv("HYDRA_DB", str(db))
    monkeypatch.setattr(bench.main.app.state, "router", None, raising=False)
    report = bench.benchmark(2, 2)
    assert os.environ["HYDRA_DB"] == str(db)
    assert db.read_bytes() == b"unchanged"
    assert len(report["batches"]) == 4
    assert all(b["successful"] == 2 and not b["errors"] for b in report["batches"])
