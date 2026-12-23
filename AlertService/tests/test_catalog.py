"""The behaviours every installation starts with.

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
class CatalogTests(unittest.TestCase):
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
