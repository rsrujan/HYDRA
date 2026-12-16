import json
import sys

import pytest

from backend.engine import terrain_slope as slope


def point(d, h):
    return {"distance_m": d, "elevation_m": h}


def test_madhapur_recording():
    result = slope.calculate_slopes(slope.demo_samples())
    assert result["segment_count"] == 17
    assert result["distance_m"] == 1693.78
    assert result["ascent_m"] == 18
    assert result["descent_m"] == 23
    assert result["net_change_m"] == -5
    assert result["net_grade_percent"] == -0.295
    assert result["min_grade_percent"] == -5.019
    assert result["max_grade_percent"] == 6.022
    assert result["segments"][14]["slope_percent"] == 6.022
    assert result["affects_routing"] is False


@pytest.mark.parametrize("rise,expected", [(6, 6), (-6, -6), (0, 0), (0.5, 0.5)])
def test_signed_grade(rise, expected):
    result = slope.calculate_slopes([point(50, 562), point(150, 562 + rise)])
    assert result["segments"][0]["slope_percent"] == expected
    assert result["net_grade_percent"] == expected


def test_unequal_spacing():
    result = slope.calculate_slopes([point(0, 0), point(50, 5), point(200, 5)])
    assert result["net_grade_percent"] == 2.5
    assert [s["slope_percent"] for s in result["segments"]] == [10, 0]


@pytest.mark.parametrize("samples", [
    [], [point(0, 0)], [point(1, 1), point(1, 2)], [point(2, 2), point(1, 1)],
    [point(-1, 1), point(1, 1)], [point(0, 1), point(1, None)],
    [point(0, 1), point(1, float("nan"))], [point(0, 1), point(float("inf"), 2)],
    [point(0, False), point(1, 2)], [point(0, 1), {"distance_m": 1}],
])
def test_invalid_samples(samples):
    with pytest.raises(ValueError):
        slope.calculate_slopes(samples)


def test_default_route_with_recorded_heights(monkeypatch, capsys):
    from backend.services import elevation_service

    def recorded_heights(samples):
        recorded = slope.demo_samples()
        assert [s["distance_m"] for s in samples] == pytest.approx(
            [s["distance_m"] for s in recorded], abs=0.05)
        return [s["elevation_m"] for s in recorded]

    monkeypatch.setattr(elevation_service, "get_elevations", recorded_heights)
    monkeypatch.setattr(sys, "argv", ["terrain_slope"])
    slope.main()
    output = json.loads(capsys.readouterr().out)
    assert output["segment_count"] == 17
    assert output["net_change_m"] == -5
