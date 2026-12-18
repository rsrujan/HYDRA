from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from backend.engine import environmental_route as er
from backend.engine import prepared_segments as ps
from backend.engine import segment_cache


@pytest.fixture(scope="module")
def graph(tmp_path_factory):
    rows, _ = segment_cache.load(tmp_path_factory.mktemp("prepared"))
    return er.Router(er.load_graph()), rows


@pytest.fixture
def setup(graph, monkeypatch):
    router, rows = graph
    loader = Mock(return_value=(rows, "hit"))
    monkeypatch.setattr(segment_cache, "load", loader)
    monkeypatch.setattr(segment_cache, "fingerprint", lambda: "a")
    return ps.SegmentStore(router), loader


@pytest.mark.parametrize("layer", ["water", "wetland", "stream"])
@pytest.mark.parametrize("factor", [0, 2, 5, 10])
def test_identical_results(graph, setup, layer, factor):
    router, rows = graph
    store, _ = setup
    for reports in ([], [dict(latitude=17.4496259, longitude=78.3958652,
                              current_risk=0.95, radius=110)]):
        args = (er.START, er.DESTINATION, reports)
        expected = er.compare(router, rows, *args, layer=layer, factor=factor)
        assert er.compare(router, store.get(layer), *args, layer=layer, factor=factor) == expected


def test_reuse(setup):
    store, load = setup
    first = store.get("water")
    assert first is store.get("water")
    assert first is not store.get("stream")
    load.assert_called_once()
    with pytest.raises(TypeError):
        first.edges[(0, 1, 2)] = None


def test_single_build(setup):
    store, load = setup
    with ThreadPoolExecutor(max_workers=4) as pool:
        layers = list(pool.map(store.get, ["water"] * 8))
    assert all(layer is layers[0] for layer in layers)
    load.assert_called_once()


def test_refresh(setup, monkeypatch):
    store, load = setup
    first = store.get("water")
    monkeypatch.setattr(segment_cache, "fingerprint", lambda: "b")
    assert first is not store.get("water")
    assert load.call_count == 2


def test_failed_change(setup, monkeypatch):
    store, load = setup
    store.get("water")
    monkeypatch.setattr(segment_cache, "fingerprint", lambda: "b")
    load.side_effect = OSError("unavailable")
    with pytest.raises(OSError):
        store.get("water")


def test_change_during_load(setup, monkeypatch):
    store, _ = setup
    monkeypatch.setattr(segment_cache, "fingerprint", Mock(side_effect=["a", "b"]))
    with pytest.raises(ValueError, match="changed"):
        store.get("water")


def test_lazy_and_request_local(setup):
    store, _ = setup
    layer = store.get("water")
    first = layer.costs(store.router, [], "water", 2)
    second = layer.costs(store.router, [], "water", 5)
    assert not first and not second
    edge = next(iter(layer.edges))
    assert first[edge] is first[edge]
    assert len(first) == 1 and not second
    assert second[edge]["combined_cost"] > first[edge]["combined_cost"]


def test_mismatch(setup):
    store, _ = setup
    with pytest.raises(ValueError, match="mismatch"):
        store.get("water").costs(store.router, [], "stream", 2)
