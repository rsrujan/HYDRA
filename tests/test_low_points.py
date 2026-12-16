import json
import sys

import pytest

from backend.engine import terrain_slope
from backend.engine.low_points import find_low_points


def profile(*heights):
    return [{"distance_m": i * 100, "elevation_m": h} for i, h in enumerate(heights)]


def test_recorded_route(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["terrain_slope", "--demo", "--low-points"])
    terrain_slope.main()
    data = json.loads(capsys.readouterr().out)
    assert data["demo"] is True
    assert data["affects_routing"] is False
    assert data["candidate_count"] == 4
    lows = data["candidates"]
    assert [c["start_m"] for c in lows] == [298.9, 597.8, 797.07, 1295.24]
    assert [c["relative_depth_m"] for c in lows] == [2, 2, 1, 3]
    assert lows[-1] == {
        "start_m": 1295.24, "end_m": 1394.88, "elevation_m": 562,
        "bottom_samples": 2, "previous_elevation_m": 565, "next_elevation_m": 568,
        "relative_depth_m": 3,
    }


@pytest.mark.parametrize("heights", [
    (1, 2, 3), (3, 2, 1), (2, 2, 2), (1, 2, 2, 1),
    (1, 1, 2), (2, 1, 1), (3, 2, 2, 1),
])
def test_no_bounded_minimum(heights):
    assert find_low_points(profile(*heights))["candidates"] == []


def test_long_flat_and_single_minimum():
    points = profile(3, 1, 1, 1, 3, 0, 4)
    points[3]["distance_m"] = 375
    a, b = find_low_points(points)["candidates"]
    assert (a["start_m"], a["end_m"], a["bottom_samples"]) == (100, 375, 3)
    assert b["start_m"] == b["end_m"] == 500


def test_unrounded_heights():
    assert find_low_points(profile(1, 0.9999, 1))["candidate_count"] == 1


@pytest.mark.parametrize("bad", [None, True, float("nan"), float("inf"), "10"])
def test_unknown_height_is_not_a_low_point(bad):
    with pytest.raises(ValueError):
        find_low_points(profile(3, bad, 4))


@pytest.mark.parametrize("distance", [-1, 0, 200, None])
def test_invalid_distance(distance):
    samples = profile(3, 1, 3)
    samples[1]["distance_m"] = distance
    with pytest.raises(ValueError):
        find_low_points(samples)


def test_insufficient_evidence():
    with pytest.raises(ValueError, match="three samples"):
        find_low_points(profile(3, 1))


@pytest.mark.parametrize("heights, expected", [
    ((580, 570, 576), 6),
    ((576, 570, 580), 6),
    ((575, 570, 575), 5),
    ((580, 570, 570, 570, 576), 6),
    ((590, 572, 570, 571, 580), 1),
    ((0, -2, -1), 1),
    ((1.1, 1, 1.5), 0.1),
])
def test_depth_uses_lower_immediate_neighbor(heights, expected):
    result = find_low_points(profile(*heights))
    assert result["candidate_count"] == 1
    assert result["candidates"][0]["relative_depth_m"] == pytest.approx(expected)


def test_depth_overflow():
    with pytest.raises(ValueError, match="numeric range"):
        find_low_points(profile(1e308, -1e308, 1e308))
