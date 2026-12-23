"""Report days are Vietnamese days. Needs the packages in requirements.txt.

The database tests only run against an empty database made for them:
LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
"""

import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

TEST_DATABASE = os.getenv("LV_TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DATABASE or "postgresql+psycopg://nobody@localhost/none"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from openpyxl import load_workbook
    from sqlalchemy import text

    from app.routers.statistics import export_excel, period, summary
    from app.store import engine
    MISSING = False
except ModuleNotFoundError as error:
    if error.name and error.name.startswith("app"):
        raise
    MISSING = True

HANOI = timezone(timedelta(hours=7))


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A moment on the wall clock in Vietnam."""
    return datetime(2026, 12, day, hour, minute, tzinfo=HANOI)


@unittest.skipIf(MISSING, "needs the packages in requirements.txt")
class PeriodTests(unittest.TestCase):
    def test_days_start_and_end_at_midnight_in_vietnam(self):
        self.assertEqual((at(1, 0), at(4, 0)), period(date(2026, 12, 1), date(2026, 12, 3)))

    def test_early_morning_already_counts_as_today(self):
        start, end = period(None, None, now=at(23, 6).astimezone(timezone.utc))
        self.assertEqual(at(24, 0), end)
        self.assertEqual(30, (end - start).days)


@unittest.skipIf(MISSING or not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA alert"))  # fails, on purpose, on a database already in use
            db.execute(text("CREATE TABLE alert.alerts (id text, detected_at timestamptz, camera_id text, "
                            "camera_name text, place_name text, behavior_code text, behavior_name text, "
                            "severity text, status text, zone_id text, confidence float)"))
            for name, moment in (("late-22", at(22, 23, 59)), ("midnight-23", at(23, 0)), ("six-23", at(23, 6)),
                                 ("late-23", at(23, 23, 59)), ("midnight-24", at(24, 0))):
                db.execute(text("INSERT INTO alert.alerts VALUES (:id, :at, 'c', 'Cam', NULL, 'SIT', 'Ngồi', "
                                "'WARNING', 'NEW', 'z', .9)"), {"id": name, "at": moment})

    @classmethod
    def tearDownClass(cls):
        with engine.begin() as db:
            db.execute(text("DROP SCHEMA alert CASCADE"))
        engine.dispose()

    def report(self, first, last):
        with engine.connect() as db:
            return summary(date(2026, 12, first), date(2026, 12, last), None, None, None, {}, db)

    def test_six_in_the_morning_belongs_to_the_same_day(self):
        report = self.report(22, 24)
        self.assertEqual([("2026-12-22", 1), ("2026-12-23", 3), ("2026-12-24", 1)],
                         [(row["day"], row["count"]) for row in report["daily"]])
        self.assertEqual(5, report["total"])

    def test_one_day_report_holds_exactly_that_day(self):
        report = self.report(23, 23)
        self.assertEqual((3, "2026-12-23", "2026-12-23", "Asia/Ho_Chi_Minh"),
                         (report["total"], report["from"], report["to"], report["timezone"]))
        self.assertEqual([{"day": "2026-12-23", "count": 3}], report["daily"])

    def test_excel_shows_vietnamese_time(self):
        with engine.connect() as db:
            response = export_excel(date(2026, 12, 23), date(2026, 12, 23), None, None, None, {}, db)

        async def body():
            return b"".join([part async for part in response.body_iterator])

        import asyncio
        rows = list(load_workbook(BytesIO(asyncio.run(body()))).active.values)
        self.assertEqual("Thời gian (giờ Việt Nam)", rows[0][1])
        self.assertEqual([("late-23", "2026-12-23 23:59:00"), ("six-23", "2026-12-23 06:00:00"),
                          ("midnight-23", "2026-12-23 00:00:00")], [row[:2] for row in rows[1:]])
        self.assertIn("lv-vision-alerts-2026-12-23-2026-12-23.xlsx", response.headers["content-disposition"])


if __name__ == "__main__":
    unittest.main()
