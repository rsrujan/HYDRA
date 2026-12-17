from datetime import datetime

import pytest

from backend.engine import historical_rain as hr


@pytest.fixture
def report():
    return dict(report_id="test", area="Madhapur", event_start_ist="2025-03-21",
                event_end_ist="2025-03-21")


@pytest.fixture
def archive():
    first = datetime(2025, 3, 19, 20)
    times = [(first + i * hr.HOUR).isoformat(timespec="minutes") for i in range(48)]
    return dict(timezone="GMT", utc_offset_seconds=0, latitude=17.45, longitude=78.39,
                hourly_units=dict(time="iso8601", rain="mm"),
                hourly=dict(time=times, rain=list(range(48))))


def test_local_boundaries_and_no_future_rain(report, archive):
    rows = hr.reconstruct(report, archive)
    assert len(rows) == 24
    assert rows[0]["window_end_ist"] == "2025-03-21T00:30+05:30"
    assert rows[-1]["window_end_ist"] == "2025-03-21T23:30+05:30"
    assert rows[0]["rain_3h_mm"] == 21 + 22 + 23
    assert rows[0]["rain_6h_mm"] == sum(range(18, 24))
    assert rows[0]["rain_24h_mm"] == sum(range(24))
    assert rows[-1]["rain_1h_mm"] == 46
    assert "flood_label" not in rows[0]


@pytest.mark.parametrize("missing", ["null", "absent"])
def test_gaps_do_not_shift_hours(report, archive, missing):
    if missing == "null":
        archive["hourly"]["rain"][20] = None
    else:
        for column in archive["hourly"].values():
            column.pop(20)
    rows = hr.reconstruct(report, archive)
    assert rows[0]["rain_3h_mm"] == 66
    assert rows[0]["rain_6h_mm"] is None
    assert hr.summary(rows)["rain_6h_mm"]["available"] == 21


@pytest.mark.parametrize("bad", [True, -1, float("nan"), "0", float("inf")])
def test_invalid_amount(archive, bad):
    archive["hourly"]["rain"][0] = bad
    with pytest.raises(ValueError):
        hr.series(archive)


def test_zero_rain(report, archive):
    archive["hourly"]["rain"] = [0] * 48
    assert hr.reconstruct(report, archive)[0]["rain_24h_mm"] == 0


def test_duplicate(archive):
    archive["hourly"]["time"][1] = archive["hourly"]["time"][0]
    with pytest.raises(ValueError):
        hr.series(archive)


@pytest.mark.parametrize("change", [dict(utc_offset_seconds=19800), dict(latitude=0),
                                    dict(hourly_units=dict(time="iso8601", rain="inch"))])
def test_metadata(archive, change):
    with pytest.raises(ValueError):
        hr.series(archive | change)


def test_no_coverage(report, archive):
    archive["hourly"]["rain"] = [None] * 48
    with pytest.raises(ValueError):
        hr.reconstruct(report, archive)
