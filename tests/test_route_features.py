import csv
import pytest
from backend.engine import route_features as rf


def rows(heights, total=24):
    points = [dict(distance_m=100*i, latitude=17.45, longitude=78.39+i*.001,
                   elevation_m=h) for i, h in enumerate(heights)]
    rain = dict(end="2026-12-16T22:00", requested=rf.LOCATION,
                rainfall_3h_mm=3, rainfall_6h_mm=6, rainfall_24h_mm=total,
                average_intensity_mm_per_hour={"3": 1, "6": 1, "24": 1 if total else None})
    return rf.build_rows(points, rain, {"features": []}, mode="demo")


def test_demo(tmp_path, monkeypatch):
    monkeypatch.setattr(rf.rainfall_service, "get_recent_rainfall", lambda: pytest.fail("network"))
    data = rf.snapshot(True)
    assert len(data) == 18
    assert [r["low_point_id"] for r in data if r["is_low_point"]] == [1, 2, 3, 4, 4]
    assert [r["relative_depth_m"] for r in data if r["is_low_point"]] == [2, 2, 1, 3, 3]
    assert data[3]["incoming_grade_pct"] == -4.015
    assert data[3]["distance_to_water_m"] == pytest.approx(904.64, abs=.1)
    assert len({r["distance_to_water_m"] for r in data}) > 1
    assert len({r["rain_end_ist"] for r in data}) == 1
    path = tmp_path / "demo.csv"
    rf.write_csv(data, path)
    with path.open() as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == 18 and all(r["flood_label"] == "" for r in saved)
    assert saved[0]["incoming_grade_pct"] == ""
    assert saved[0]["rainfall_3h_mm"] == "0"
    with pytest.raises(FileExistsError):
        rf.write_csv(data, path)


def test_incomplete_history():
    r = rows([5, 4, 5], None)[1]
    assert r["rainfall_3h_mm"] == 3 and r["rainfall_24h_mm"] is None
    assert r["intensity_24h_mm_per_hour"] is r["experimental_exposure"] is None


def test_missing_layer():
    r = rows([4, 5, 4])[1]
    assert r["distance_to_water_m"] is r["distance_to_stream_m"] is None
    assert r["distance_to_wetland_m"] is None
    assert r["experimental_exposure"] == pytest.approx(.084)


@pytest.mark.parametrize("heights,flags", [
    ([4, 5], [None, None]),
    ([4, 4, 5, 6, 6], [None, None, 0, None, None]),
    ([5, 3, 3, 5], [None, 1, 1, None]),
    ([5, 5, 5], [None, None, None]),
    ([2, 4, 2], [None, 0, None]),
])
def test_bounds(heights, flags):
    data = rows(heights)
    assert [r["is_low_point"] for r in data] == flags
    assert data[0]["relative_depth_m"] is data[-1]["relative_depth_m"] is None


def test_live_path_with_provider_fixtures(monkeypatch):
    monkeypatch.setattr(rf.elevation_service, "get_elevations", lambda p: [560] * len(p))
    rain = dict(end="2026-12-16T21:00", requested=rf.LOCATION, rainfall_3h_mm=50,
                rainfall_6h_mm=80, rainfall_24h_mm=100,
                average_intensity_mm_per_hour={"3": 16.667, "6": 13.333, "24": 4.167})
    monkeypatch.setattr(rf.rainfall_service, "get_recent_rainfall", lambda: rain)
    data = rf.snapshot(False)
    assert len(data) == 18
    assert all(r["experimental_exposure"] == .72 and r["mode"] == "live" for r in data)
