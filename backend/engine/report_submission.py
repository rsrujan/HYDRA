from contextlib import closing
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .hazard_manager import connect


def submit_hazard_report(latitude, longitude, severity, radius=100, expiry_hours=24):
    if not (
        -90 <= latitude <= 90
        and -180 <= longitude <= 180
        and 0 <= severity <= 1
        and 0 < radius <= 2000
        and 0 < expiry_hours <= 168
    ):
        raise ValueError("Check coordinates, severity, radius and expiry.")
    now = datetime.now(timezone.utc)
    report = dict(
        report_id="USR-" + uuid4().hex[:12].upper(),
        latitude=latitude,
        longitude=longitude,
        severity=severity,
        radius=radius,
        source_type="manual",
        status="active",
        reported_at=now.isoformat(timespec="microseconds"),
        expires_at=(now + timedelta(hours=expiry_hours)).isoformat(
            timespec="microseconds"
        ),
    )
    with closing(connect()) as db, db:
        db.execute(
            """INSERT INTO reports VALUES(:report_id,:latitude,:longitude,
                 :severity,:radius,:source_type,:status,:reported_at,:expires_at)""",
            report,
        )
    return report
