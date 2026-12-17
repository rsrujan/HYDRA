import math

import pytest

from backend.engine import hotspot_proximity as hp


def test_demo():
    rows = hp.calculate(hp.samples(None), {}, demo=True)
    assert len(rows) == 18
    assert rows[0]["distance_to_site_m"] == 200
    assert hp.decay(200) == pytest.approx(math.exp(-1), rel=1e-12)
    assert rows[0]["experimental_proximity"] == round(math.exp(-1), 6)
    assert all(r["nearest_site"] == "DEMO" and not r["affects_routing"] for r in rows)


def test_empty():
    for row in hp.calculate(hp.samples(None), {}):
        assert row["distance_to_site_m"] is None
        assert row["experimental_proximity"] is None
        assert "flood_label" not in row


def test_nearest():
    samples = hp.samples(None)
    xy = hp.project(samples[0])
    sites = {"18": xy, "17": xy, "19": hp.project(samples[-1])}
    result = hp.calculate(samples, sites)
    assert result[0]["nearest_site"] == "17"
    assert result[0]["experimental_proximity"] == 1
    assert result[-1]["nearest_site"] == "19"
    with pytest.raises(ValueError):
        hp.calculate(samples, sites, demo=True)


@pytest.mark.parametrize("d,scale", [(-1, 1), (0, 0), (1, -1), (math.nan, 1),
                                      (math.inf, 1), (1, math.inf), (1, math.nan)])
def test_invalid(d, scale):
    with pytest.raises(ValueError):
        hp.decay(d, scale)


def register(tmp_path, first):
    path = tmp_path / "register.csv"
    lines = [",".join(hp.FIELDS), first] + [f"{i},pending,,,," for i in range(18, 23)]
    path.write_text("\n".join(lines))
    return path


@pytest.mark.parametrize("first", [
    "17,verified,17.45,78.39,,reviewer", "17,verified,17.45,78.39,test,",
    "17,verified,nan,78.39,test,user", "17,verified,17.45,79,test,user",
    "17,exact,17.45,78.39,test,user", "18,pending,,,,", "16,pending,,,,",
])
def test_bad_register(tmp_path, first):
    with pytest.raises(ValueError):
        hp.reviewed(register(tmp_path, first))


def test_review_filter(tmp_path):
    for status in ["pending", "rejected", "verified"]:
        points = hp.reviewed(register(tmp_path, f"17,{status},17.45,78.39,test,user"))
        assert list(points) == (["17"] if status == "verified" else [])


def test_protect_existing_csv(tmp_path, monkeypatch):
    path = tmp_path / "existing.csv"
    path.write_text("existing")
    monkeypatch.setattr("sys.argv", ["cli", "--demo", "--csv", str(path)])
    with pytest.raises(SystemExit) as error:
        hp.main()
    assert error.value.code == 2
    assert path.read_text() == "existing"
