import json
import sys

import pytest

from backend.engine import segment_cache as cache


@pytest.fixture
def builds(monkeypatch):
    calls = []

    def build():
        calls.append(1)
        return [dict(u="1", v="2", key="0", water_proximity=0.5,
                     stream_proximity=0, wetland_proximity=1, hotspot_proximity=None)]

    monkeypatch.setattr(cache, "build", build)
    monkeypatch.setattr(cache, "fingerprint", lambda: "initial")
    return calls


def test_reuse(tmp_path, builds):
    rows, status = cache.load(tmp_path)
    assert status == "miss"
    assert cache.load(tmp_path) == (rows, "hit")
    assert len(builds) == 1


def test_refresh(tmp_path, builds):
    cache.load(tmp_path)
    assert cache.load(tmp_path, refresh=True)[1] == "refresh"
    assert len(builds) == 2


def test_stale(tmp_path, builds, monkeypatch):
    cache.load(tmp_path)
    monkeypatch.setattr(cache, "fingerprint", lambda: "updated")
    assert cache.load(tmp_path)[1] == "stale"
    assert cache.load(tmp_path)[1] == "hit"
    assert len(builds) == 2


@pytest.mark.parametrize("target", ["graph", "osm", "sites", "reviews", "scale"])
def test_actual_fingerprint(tmp_path, monkeypatch, target):
    path = tmp_path / "source"
    path.write_bytes(b"one")
    for module, name in [(cache, "GRAPH_FILE"), (cache.features.water, "OSM"),
                         (cache.features.sites, "SITES"), (cache.features.sites, "REVIEWS")]:
        monkeypatch.setattr(module, name, path)
    before = cache.fingerprint()
    if target == "scale":
        monkeypatch.setattr(cache.scores, "DECAY_M", 300)
    else:
        changed = tmp_path / "new"
        changed.write_bytes(b"two")
        module, name = {"graph": (cache, "GRAPH_FILE"), "osm": (cache.features.water, "OSM"),
                        "sites": (cache.features.sites, "SITES"),
                        "reviews": (cache.features.sites, "REVIEWS")}[target]
        monkeypatch.setattr(module, name, changed)
    assert cache.fingerprint() != before


@pytest.mark.parametrize("damage", ["truncated", "modified"])
def test_repair(tmp_path, builds, damage):
    rows, _ = cache.load(tmp_path)
    path = tmp_path / cache.NAME
    text = path.read_text()
    path.write_text("{" if damage == "truncated" else text.replace("0.5", "0.8"))
    assert cache.load(tmp_path) == (rows, "corrupt")
    assert len(builds) == 2


def test_input_changed_during_build(tmp_path, builds, monkeypatch):
    keys = iter(["old", "new"])
    monkeypatch.setattr(cache, "fingerprint", lambda: next(keys))
    with pytest.raises(ValueError, match="sources changed"):
        cache.load(tmp_path)
    assert not (tmp_path / cache.NAME).exists()


def test_failed_replace_preserves_cache(tmp_path, builds, monkeypatch):
    rows, _ = cache.load(tmp_path)

    def fail(*args):
        raise OSError("locked")

    monkeypatch.setattr(cache.os, "replace", fail)
    with pytest.raises(OSError, match="locked"):
        cache.load(tmp_path, refresh=True)
    assert cache.load(tmp_path) == (rows, "hit")
    assert list(tmp_path.iterdir()) == [tmp_path / cache.NAME]


def test_cli(tmp_path, builds, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["cache", "--cache-dir", str(tmp_path)])
    for expected in ("miss", "hit"):
        cache.main()
        result = json.loads(capsys.readouterr().out)
        assert result["cache"] == expected
        assert result["scored"]["hotspot"] == 0
        assert result["scored"]["stream"] == 1
        assert result["affects_routing"] is False
