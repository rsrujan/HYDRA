import csv
import json
import sys

import pytest

from backend.engine import segment_scores as scores

ROW = "1,2,0,12.5,111|112,100,200,600,"


def write(tmp_path, *rows):
    path = tmp_path / "edges.csv"
    path.write_text(",".join(scores.FIELDS) + "\n" + "\n".join(rows), encoding="utf-8")
    return path


def test_known_distances(tmp_path):
    row, = scores.score_csv(write(tmp_path, ROW))
    assert row["water_proximity"] == 0.606531
    assert row["wetland_proximity"] == 0.367879
    assert row["stream_proximity"] == 0.049787
    assert row["hotspot_proximity"] is None
    assert row["osm_way_ids"] == "111|112"
    assert row["experimental"] and not row["affects_routing"]


def test_zero_and_missing(tmp_path):
    row, = scores.score_csv(write(tmp_path, "1,2,0,10,11,,,,0"))
    assert row["hotspot_proximity"] == 1
    assert row["water_proximity"] is None


def test_identity(tmp_path):
    rows = scores.score_csv(write(tmp_path, ROW, "2,1,0,10,11,,,,", "1,2,1,10,12,,,,"))
    assert len(rows) == 3
    with pytest.raises(ValueError, match="Duplicate"):
        scores.score_csv(write(tmp_path, ROW, ROW))


@pytest.mark.parametrize("bad", ["nan", "-1", "inf", "unknown", "0,extra"])
def test_bad_distance_or_width(tmp_path, bad):
    with pytest.raises(ValueError, match="Line 2"):
        scores.score_csv(write(tmp_path, ROW + bad))


@pytest.mark.parametrize("rows", [[], [ROW[:-1]], [ROW.replace("12.5", "0")], ["x" + ROW]])
def test_invalid_rows(tmp_path, rows):
    with pytest.raises(ValueError):
        scores.score_csv(write(tmp_path, *rows))


def test_schema(tmp_path):
    path = write(tmp_path, ROW)
    path.write_text("u,v,key\n1,2,0\n")
    with pytest.raises(ValueError, match="header"):
        scores.score_csv(path)


def test_command(tmp_path, capsys, monkeypatch):
    path = write(tmp_path, ROW)
    out = tmp_path / "scores.csv"
    monkeypatch.setattr(sys, "argv", ["scores", "--segments", str(path), "--csv", str(out)])
    scores.main()
    result = json.loads(capsys.readouterr().out)
    assert result["scored"] == dict(water=1, wetland=1, stream=1, hotspot=0)
    with out.open(newline="") as stream:
        row, = csv.DictReader(stream)
    assert row["hotspot_proximity"] == ""
    assert row["water_proximity"] == "0.606531"
    with pytest.raises(SystemExit):
        scores.main()
