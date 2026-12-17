import itertools
import math

import pytest

from backend.engine import environmental_assessment as env


@pytest.mark.parametrize("mask", list(itertools.product([False, True], repeat=4)))
def test_missing_combinations(mask):
    weights = [4, 3, 2, 1]
    values = [0.8, 0.6, 0.4, 0.2]
    inputs = [x if present else None for x, present in zip(values, mask)]
    result = env.weighted_score(*inputs)
    denominator = sum(w for w, present in zip(weights, mask) if present)
    assert result["available_weight"] == denominator / 10
    if denominator:
        expected = sum(w*x for w, x in zip(weights, inputs) if x is not None) / denominator
        assert result["experimental_score"] == pytest.approx(expected, abs=0.000001)
    else:
        assert result["experimental_score"] is None


def test_zero_is_present():
    assert env.weighted_score(0, None, None, None)["experimental_score"] == 0
    assert env.weighted_score(1, 1, 1, 0)["experimental_score"] == 0.9


@pytest.mark.parametrize("bad", [-0.1, 1.1, math.nan, math.inf, True, "0"])
def test_reject_invalid(bad):
    with pytest.raises(ValueError):
        env.weighted_score(0, 0, bad, None)


def test_demo_and_csv_equivalent(tmp_path):
    rows = env.rf.snapshot(True)
    path = tmp_path / "features.csv"
    env.rf.write_csv(rows, path)
    actual = env.assess(env.hp.samples(path), {})
    expected = env.assess(rows, {})
    assert [r["experimental_score"] for r in actual] == [r["experimental_score"] for r in expected]
    assert actual[0]["terrain"] is None
    assert actual[3]["rainfall"] == 0
    assert actual[3]["available_weight"] == 0.9
    assert all(r["hotspot"] is None and not r["affects_routing"] for r in actual)
    assert all("flood_label" not in r for r in actual)


def test_site_and_normalization():
    row = dict(mode="demo", route_type="shortest", sample_index=0, distance_m=0,
               latitude=17.45, longitude=78.39, rain_end_ist="2025-01-01T12:00",
               relative_depth_m=5, distance_to_water_m=0, experimental_exposure=1)
    result = env.assess([row], {"17": env.hp.project(row)})[0]
    assert result["experimental_score"] == 1
    assert result["missing"] == ""
