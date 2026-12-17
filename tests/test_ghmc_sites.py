import pytest

from backend.engine import ghmc_sites as gs


def test_snapshot():
    rows = gs.search()
    assert gs.summary(rows)["sites"] == 6
    assert all(r["status"] == "review_only" and "flood_label" not in r for r in rows)
    assert any(r["serial"] == "18" and r["match"] == "exact" for r in rows)


def test_multiple_and_missing(tmp_path):
    osm = tmp_path / "tiny.osm"
    osm.write_text('<osm><node id="1"><tag k="name" v="Raheja"/></node>'
                   '<way id="1"><tag k="name" v="RAHEJA Road"/></way>'
                   '<node id="2"><tag k="name" v="Rahejas"/></node>'
                   '<node id="3"><tag k="addr:street" v="Hitex"/></node></osm>')
    rows = gs.search(osm=osm)
    assert [r["match"] for r in rows if r["term"] == "raheja"] == ["exact", "partial"]
    assert gs.summary(rows)["sites_with_name_hits"] == 1
    assert gs.summary(rows)["labels_created"] == 0
    assert not gs.summary(rows)["affects_routing"]
    path = tmp_path / "test.csv"
    gs.export(rows, path)
    with pytest.raises(FileExistsError):
        gs.export(rows, path)


@pytest.mark.parametrize("old,new", [("17,", "18,"), ("location", "flood_label"),
                                     ("hitex|shilparamam", "hitex|"),
                                     ("hitex|shilparamam", "hitex|HITEX")])
def test_invalid_inventory(tmp_path, old, new):
    path = tmp_path / "bad.csv"
    path.write_text(gs.SITES.read_text().replace(old, new))
    with pytest.raises(ValueError):
        gs.read_sites(path)
