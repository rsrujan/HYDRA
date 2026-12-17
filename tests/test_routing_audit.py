import os

import pytest

from backend.engine import routing_audit as audit


@pytest.fixture(scope="module")
def results():
    return audit.run()


def test_store_isolation(tmp_path, monkeypatch):
    path = tmp_path / "existing.sqlite3"
    path.write_bytes(b"untouched")
    monkeypatch.setenv("HYDRA_DB", str(path))
    audit.scenarios()
    assert os.environ["HYDRA_DB"] == str(path)
    assert path.read_bytes() == b"untouched"


def test_boundaries(results):
    assert results["before"] == results["expired"]
    assert results["before"]["same_geometry"]
    assert results["before"]["active"] == 0
    assert results["just_before_expiry"]["active"] == 1
    assert results["expired"]["severity"] is None


def test_decay(results):
    assert results["fresh"]["severity"] == 0.95
    assert results["after_12h"]["severity"] == 0.475
    assert results["just_before_expiry"]["severity"] == 0.2375
    assert results["after_12h"]["shortest_score"] == pytest.approx(
        results["fresh"]["shortest_score"] / 2, abs=1e-6)


def test_detour(results):
    fresh = results["fresh"]
    assert not fresh["same_geometry"]
    assert fresh["extra_m"] > 0
    assert fresh["risk_aware_score"] < fresh["shortest_score"]


def test_shortest_distance_unchanged(results):
    assert len({row["shortest_m"] for row in results.values()}) == 1
