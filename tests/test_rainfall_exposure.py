import pytest

from backend.engine.rainfall_exposure import calculate_exposure


def sample(a, b, c):
    return {"rainfall_3h_mm": a, "rainfall_6h_mm": b, "rainfall_24h_mm": c}


def test_disjoint_windows():
    data = sample(50, 80, 100)
    data["end"] = "2026-12-16T21:00"
    result = calculate_exposure(data)
    assert result["rainfall_mm_by_age"] == {"0-3h": 50, "3-6h": 30, "6-24h": 20}
    assert result["weighted_mm"] == 72
    assert result["exposure_score"] == pytest.approx(0.72)
    assert result["experimental"] is True
    assert result["affects_routing"] is False
    assert result["end"] == data["end"]


@pytest.mark.parametrize("totals,expected", [
    ((0, 0, 0), 0), ((10, 10, 10), 0.10), ((0, 10, 10), 0.06),
    ((0, 0, 10), 0.02), ((100, 100, 100), 1), ((150, 150, 150), 1),
])
def test_normalization(totals, expected):
    assert calculate_exposure(sample(*totals))["exposure_score"] == pytest.approx(expected)


@pytest.mark.parametrize("data,missing", [
    ({}, [3, 6, 24]), (sample(2, None, None), [6, 24]), (sample(0, 0, None), [24]),
])
def test_unknown_is_preserved(data, missing):
    result = calculate_exposure(data)
    assert result["missing_windows_hours"] == missing
    assert result["weighted_mm"] is None
    assert result["exposure_score"] is None
    assert result["affects_routing"] is False


@pytest.mark.parametrize("totals", [
    (-1, 0, 0), (10, 5, 20), (1, 10, 9), (True, 1, 1),
    (1, "2", 3), (0, float("nan"), 1), (0, 1, float("inf")),
])
def test_invalid_totals(totals):
    with pytest.raises(ValueError):
        calculate_exposure(sample(*totals))
