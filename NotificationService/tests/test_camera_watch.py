"""A lost camera is told once, and its return too. Needs the packages in requirements.txt.

The database tests only run against an empty database made for them:
LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

TEST_DATABASE = os.getenv("LV_TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DATABASE or "postgresql+psycopg://nobody@localhost/none"
sys.path[:0] = [str(Path(__file__).resolve().parents[1])]

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.camera_watch import observe
from app.store import Delivery, Recipient, engine, initialize

START = datetime(2026, 12, 24, 3, 0, tzinfo=timezone.utc)  # 10:00 in Vietnam


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class CameraWatchTests(unittest.TestCase):
    def setUp(self):
        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA notification"))  # fails, on purpose, on a database already in use
        self.addCleanup(self.drop)
        initialize()
        self.person("An")

    def drop(self):
        with engine.begin() as db:
            db.execute(text("DROP SCHEMA notification CASCADE"))
        engine.dispose()

    def person(self, name):
        with Session(engine) as db:
            db.add(Recipient(id=name, name=name, chat_id=name, min_severity="CRITICAL"))
            db.commit()

    def see(self, minutes: float, cameras: dict | None):
        with Session(engine) as db:
            observe(db, START + timedelta(minutes=minutes), cameras, {"cam-1": "Cửa chính"})
            db.commit()

    def watch(self, first: float, last: float, cameras: dict | None):
        """Every half minute, like the service."""
        for half in range(round(first * 2), round(last * 2) + 1):
            self.see(half / 2, cameras)

    def told(self) -> list:
        with Session(engine) as db:
            return list(db.scalars(select(Delivery.text).order_by(Delivery.id)))

    def test_silent_for_four_minutes_then_one_message_then_one_when_it_is_back(self):
        self.watch(0, 1, {"cam-1": True})
        self.watch(1.5, 5.5, {"cam-1": False})
        self.assertEqual([], self.told())
        self.watch(6, 30, {"cam-1": False})
        self.assertEqual(["🔴 Camera Cửa chính mất kết nối từ 10:01:30 ngày 24/12. Lúc này không có giám sát. "
                          "Hãy kiểm tra dây mạng và nguồn điện của camera."], self.told())
        self.watch(30.5, 31, {"cam-1": True})
        self.assertEqual(1, len(self.told()))
        self.watch(31.5, 60, {"cam-1": True})
        self.assertEqual(["🟢 Camera Cửa chính đã kết nối lại lúc 10:30:30 ngày 24/12, sau 29 phút."], self.told()[1:])

    def test_a_flickering_camera_is_one_event(self):
        for minute in range(0, 20):
            self.see(minute, {"cam-1": minute % 2 == 1})  # back for less than a minute each time
            self.see(minute + .5, {"cam-1": False})
        self.assertEqual(1, len(self.told()))

    def test_a_short_loss_is_never_told(self):
        self.watch(0, 3, {"cam-1": False})
        self.watch(3.5, 10, {"cam-1": True})
        self.watch(10.5, 14, {"cam-1": False})
        self.assertEqual([], self.told())

    def test_a_camera_switched_off_by_somebody_is_not_lost(self):
        self.watch(0, 3, {"cam-1": False})
        self.watch(3.5, 20, {})
        self.assertEqual([], self.told())

    def test_a_dead_detector_means_every_camera_is_lost(self):
        self.see(0, {"cam-1": True, "cam-2": True})
        self.watch(.5, 6, None)
        self.assertEqual(2, len(self.told()))
        self.assertIn("cam-2", "".join(self.told()))  # no name known

    def test_somebody_added_later_still_hears_about_it(self):
        with Session(engine) as db:
            db.delete(db.get(Recipient, "An"))
            db.commit()
        self.watch(0, 10, {"cam-1": False})
        self.person("Bình")
        self.watch(10.5, 12, {"cam-1": False})
        self.assertEqual(1, len(self.told()))

    def test_each_loss_is_a_new_event(self):
        for start in (0, 20):
            self.watch(start, start + 6, {"cam-1": False})
            self.watch(start + 6.5, start + 10, {"cam-1": True})
        self.assertEqual(4, len(self.told()))


if __name__ == "__main__":
    unittest.main()
