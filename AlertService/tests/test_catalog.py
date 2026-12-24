"""The behaviours every installation starts with, and data from older versions.

Only runs against an empty database made for it:
LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
"""

import os
import sys
import unittest
from pathlib import Path

TEST_DATABASE = os.getenv("LV_TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DATABASE or "postgresql+psycopg://nobody@localhost/none"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class StartTests(unittest.TestCase):
    def test_start_gives_old_evidence_its_new_address_and_changes_nothing_else(self):
        from sqlalchemy import text

        from app.store import engine, initialize

        kept = {"new": ("/detect/pose/evidence/d/a.jpg", None), "other": ("/detect/ppe/evidence/detect/sitting/a.jpg", None)}
        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA alert"))  # fails, on purpose, on a database already in use
        try:
            initialize()
            columns = "source_event_id, title, camera_id, camera_name, behavior_code, behavior_version, behavior_name, " \
                      "severity, zone_id, in_zone, confidence, posture, bbox, skeleton, metrics, clip_status, status"
            values = "'t', 'c', 'C', 'FALL', 'v1', 'F', 'CRITICAL', 'z', true, .9, 'LYING', '[]', '[]', '{}', 'READY', 'NEW'"
            rows = {**kept, "old": ("/detect/sitting/evidence/d/a.jpg", "/detect/sitting/evidence/d/c.mp4"),
                    "no clip": ("/detect/sitting/evidence/d/b.jpg", None)}
            with engine.begin() as db:
                for key, (snapshot, clip) in rows.items():
                    db.execute(text(f"INSERT INTO alert.alerts (id, {columns}, snapshot_url, clip_url, detected_at, created_at, "
                                    f"updated_at) VALUES (:id, :event, {values}, :snapshot, :clip, '2026-12-01', '2026-12-01', "
                                    f"'2026-12-02')"), {"id": key, "event": key, "snapshot": snapshot, "clip": clip})
            for _ in range(2):  # every service start runs it again
                initialize()
                with engine.connect() as db:
                    found = {row.id: (row.snapshot_url, row.clip_url) for row in db.execute(text(
                        "SELECT id, snapshot_url, clip_url FROM alert.alerts WHERE updated_at = '2026-12-02'"))}
                self.assertEqual({**kept, "old": ("/detect/pose/evidence/d/a.jpg", "/detect/pose/evidence/d/c.mp4"),
                                  "no clip": ("/detect/pose/evidence/d/b.jpg", None)}, found)
        finally:
            with engine.begin() as db:
                db.execute(text("DROP SCHEMA alert CASCADE"))
            engine.dispose()

    def test_reports_read_a_view_whose_columns_cannot_disappear_unnoticed(self):
        from sqlalchemy import text
        from sqlalchemy.exc import InternalError, OperationalError

        from app.store import engine, initialize

        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA alert"))  # fails, on purpose, on a database already in use
        try:
            for _ in range(2):  # every service start runs it again
                initialize()
            with engine.connect() as db:
                # ReportService builds the same view in its own tests: change both together.
                self.assertEqual(["id", "detected_at", "camera_id", "camera_name", "place_name", "behavior_code",
                                  "behavior_name", "severity", "status", "zone_id", "confidence"],
                                 list(db.execute(text("SELECT * FROM alert.report_alerts")).keys()))
            with self.assertRaisesRegex((InternalError, OperationalError), "report_alerts"), engine.begin() as db:
                db.execute(text("ALTER TABLE alert.alerts DROP COLUMN camera_name"))
        finally:
            with engine.begin() as db:
                db.execute(text("DROP SCHEMA alert CASCADE"))
            engine.dispose()

    def test_start_adds_missing_behaviours_and_keeps_what_people_changed(self):
        from sqlalchemy import select, text
        from sqlalchemy.orm import Session

        from app.store import Behavior, engine, initialize

        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA alert"))  # fails, on purpose, on a database already in use
        try:
            initialize()
            with Session(engine) as db:
                rows = {(row.code, row.version): row for row in db.scalars(select(Behavior))}
                self.assertEqual({("PERSON_SITTING", "v1"), ("PERSON_SITTING", "v2"), ("RESTRICTED_AREA", "v1"),
                                  ("FALL", "v1"), ("LYING_MOTIONLESS", "v1")}, set(rows))
                self.assertEqual({"PERSON_SITTING": "WARNING", "RESTRICTED_AREA": "WARNING", "FALL": "CRITICAL",
                                  "LYING_MOTIONLESS": "CRITICAL"}, {code: row.severity for (code, _), row in rows.items()})
                area = rows["RESTRICTED_AREA", "v1"]
                self.assertEqual(("Vào vùng cấm", "ZONE_DWELL", "WARNING", True, True),
                                 (area.name_vi, area.detect_template, area.severity, area.is_active, area.is_system))
                area.severity, area.is_active = "CRITICAL", False
                db.commit()
            initialize()
            with Session(engine) as db:
                area = db.scalars(select(Behavior).where(Behavior.code == "RESTRICTED_AREA")).one()
                self.assertEqual(("CRITICAL", False), (area.severity, area.is_active))
        finally:
            with engine.begin() as db:
                db.execute(text("DROP SCHEMA alert CASCADE"))
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
