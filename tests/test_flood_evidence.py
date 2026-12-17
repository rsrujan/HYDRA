import csv

import pytest

from backend.engine.flood_evidence import FIELDS, audit, read_reports


def test_inventory():
    result = audit()
    assert result["review_only_reports"] >= 3
    assert result["labels_created"] == 0
    assert not result["affects_routing"]
    assert "name" in result["osm_text_matches"]["Madhapur"]


def write(tmp_path, rows, fields=FIELDS):
    path = tmp_path / "reports.csv"
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.mark.parametrize("change", [
    {"status": "verified"}, {"signal": "dry"}, {"area": ""},
    {"url": "https://"}, {"article_date_ist": "2001-01-01"},
    {"event_end_ist": "2000-01-01"}, {"event_start_ist": "bad"},
])
def test_invalid(tmp_path, change):
    row = list(read_reports())[0]
    with pytest.raises(ValueError):
        list(read_reports(write(tmp_path, [row | change])))


def test_no_label_column(tmp_path):
    with pytest.raises(ValueError, match="columns"):
        list(read_reports(write(tmp_path, [], FIELDS + ["flood_label"])))


def test_duplicate_source(tmp_path):
    row = list(read_reports())[0]
    with pytest.raises(ValueError, match="Duplicate"):
        list(read_reports(write(tmp_path, [row, row | {"report_id": "other"}])))


def test_unknown_area(tmp_path):
    osm = tmp_path / "empty.osm"
    osm.write_text("<osm/>", encoding="utf-8")
    assert audit(osm=osm)["osm_text_matches"]["Madhapur"] == []
