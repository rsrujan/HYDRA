import csv

import pytest

from backend.engine import validate_features as vf


@pytest.fixture(scope="module")
def demo():
    return vf.rf.snapshot(True), vf.rf.water.extract_water()


@pytest.fixture
def check(tmp_path, demo, monkeypatch):
    source, layer = demo
    monkeypatch.setattr(vf.rf.water, "extract_water", lambda: layer)

    def run(changes=None, shared=None):
        rows = [dict(r, **(shared or {})) for r in source]
        rows[3].update(changes or {})
        path = tmp_path / "test.csv"
        vf.rf.write_csv(rows, path)
        before = path.read_bytes()
        report = vf.validate(path)
        assert before == path.read_bytes()
        return report

    return run


def test_unlabelled_export(check):
    result = check()
    assert result["valid"] and result["labelled_rows"] == 0
    assert result["unknown_labels"] == 18
    assert result["blank_cells_by_column"]["is_low_point"] == 3


@pytest.mark.parametrize("key,value", [
    ("sample_index", 2), ("distance_m", 0), ("latitude", 95), ("longitude", 78.7),
    ("elevation_m", None), ("elevation_m", 99999), ("incoming_grade_pct", 10),
    ("low_point_id", None), ("is_low_point", 0), ("relative_depth_m", 42),
    ("distance_to_water_m", -1), ("distance_to_stream_m", None),
    ("distance_to_wetland_m", 0), ("rain_end_ist", "2026-12-16T12:00"),
    ("experimental_exposure", "nan"), ("flood_label", 1), ("mode", "live")
])
def test_invalid_row(check, key, value):
    assert not check({key: value})["valid"]


@pytest.mark.parametrize("change", [
    {"rainfall_24h_mm": -1}, {"rainfall_3h_mm": 3, "intensity_3h_mm_per_hour": 1},
    {"rain_end_ist": "2026-12-16T22:30"}, {"rainfall_6h_mm": None},
    {"intensity_24h_mm_per_hour": 1}, {"experimental_exposure": 0.9},
    {"rain_area_lat": 0}, {"route_type": "other"},
])
def test_inconsistent_snapshot(check, change):
    assert not check(shared=change)["valid"]


def test_missing_history(check):
    result = check(shared=dict(rainfall_24h_mm=None, intensity_24h_mm_per_hour=None,
                               experimental_exposure=None))
    assert result["valid"] and len(result["warnings"]) == 2


@pytest.mark.parametrize("label,valid", [("0", True), ("1", True), ("2", False), ("dry", False)])
def test_live_label_format(check, label, valid):
    result = check({"flood_label": label}, {"mode": "live"})
    assert result["valid"] is valid
    assert result["labelled_rows"] == int(valid)


def test_header_and_shape(tmp_path):
    path = tmp_path / "broken.csv"
    for fields, row in [(vf.FIELDS[:-1], []), (vf.FIELDS + ["mode"], []), (vf.FIELDS, ["demo"])]:
        with path.open("w", newline="") as f:
            csv.writer(f).writerows([fields, row])
        with pytest.raises(ValueError):
            vf.validate(path)
