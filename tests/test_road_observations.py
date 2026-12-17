import csv

import pytest

from backend.engine import road_observations as obs


@pytest.fixture(scope="module")
def router():
    return obs.Router(obs.load_graph())


@pytest.fixture
def row(router):
    line = obs.road_index(router)["ayyappa society underpass"][(5563457537, 5563457533, 0)]
    point = line.interpolate(0.5, normalized=True)
    lon, lat = router.reverse(point.x, point.y)
    return dict(id="synthetic", road="Ayyappa Society Underpass",
                observed_ist="2024-01-01T10:00+05:30", latitude=str(lat), longitude=str(lon),
                condition="dry", source_type="field", evidence_ref="test-only",
                review="verified", reviewer="tester")


def check(tmp_path, router, *rows):
    path = tmp_path / "test.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=obs.FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return obs.audit(path, router)


def test_press_lead(router):
    result = obs.audit(router=router)
    lead = next(r for r in result["observations"] if r["id"] == "OBS-001")
    assert lead["candidates"] == 1
    assert lead["flood_label"] is None
    assert not result["affects_routing"]


@pytest.mark.parametrize("condition,label", [("dry", 0), ("flooded", 1)])
def test_direct_review(tmp_path, router, row, condition, label):
    result = check(tmp_path, router, row | {"condition": condition})
    assert result["observations"][0]["flood_label"] == label
    assert result["labelled_rows"] == 1


@pytest.mark.parametrize("change", [
    dict(condition="unknown"), dict(source_type="press"), dict(reviewer=""),
    dict(observed_ist="2025-01-01"), dict(observed_ist="2999-01-01T10:00+05:30"),
    dict(latitude="nan"), dict(longitude="78.40"), dict(road="Missing Road"),
    dict(evidence_ref=""), dict(condition="open"), dict(review="approved"),
])
def test_invalid_verification(tmp_path, router, row, change):
    with pytest.raises(ValueError):
        check(tmp_path, router, row | change)


@pytest.mark.parametrize("review", ["pending", "rejected"])
def test_no_label(tmp_path, router, row, review):
    assert check(tmp_path, router, row | dict(review=review))["labelled_rows"] == 0


def test_conflict(tmp_path, router, row):
    with pytest.raises(ValueError, match="conflicting"):
        check(tmp_path, router, row, row | dict(id="second", condition="flooded"))
