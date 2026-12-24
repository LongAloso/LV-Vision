"""Alerts reach the phones: once, in order, late rather than never. Needs the packages in requirements.txt.

The database tests only run against an empty database made for them:
LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
Nothing is sent to Zalo: a stand-in on this computer answers.
"""

import logging
import os
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TEST_DATABASE = os.getenv("LV_TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DATABASE or "postgresql+psycopg://nobody@localhost/none"
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.delivery import Sender, forget_recipient, stop_photos, usage
from app.live import Consumer
from app.store import Delivery, Notification, Recipient, engine, initialize
from app.zalo import ZaloBot, ZaloError
from fake_zalo import TOKEN, FakeZalo

NOW = datetime(2026, 12, 24, 14, 4, 12, tzinfo=timezone.utc)  # 21:04:12 in Vietnam
PICTURE = b"\xff\xd8" + b"picture" * 100


def alert(number=1, *, at=NOW, severity="CRITICAL", behavior="FALL", camera="cam-1", **changes) -> dict:
    return {"event": "lv.alert.created", "alertId": f"alert-{number}", "severity": severity,
            "title": "Người bị ngã - Cửa chính", "behaviorCode": behavior, "behaviorName": "Người bị ngã",
            "cameraId": camera, "cameraName": "Cửa chính", "placeName": "Phòng khách", "detectedAt": at.isoformat(),
            "snapshotUrl": "/detect/pose/evidence/2026-12-24/fall-1.jpg", **changes}


class PictureHandler(BaseHTTPRequestHandler):
    """Plays the gateway: pictures only with the internal key."""
    status = 200

    def log_message(self, *_):
        pass

    def do_GET(self):
        status = self.status if self.headers.get("X-Internal-Key") == "key" and "evidence" in self.path else 401
        self.send_response(status)
        self.end_headers()
        self.wfile.write(PICTURE if status == 200 else b"")


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class DeliveryTests(unittest.TestCase):
    def setUp(self):
        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA notification"))  # fails, on purpose, on a database already in use
        self.addCleanup(self.drop)
        initialize()
        self.zalo = FakeZalo()
        self.gateway = ThreadingHTTPServer(("127.0.0.1", 0), PictureHandler)
        PictureHandler.status = 200
        for server in (self.zalo, self.gateway):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.sender = self.new_sender()

    def drop(self):
        with engine.begin() as db:
            db.execute(text("DROP SCHEMA notification CASCADE"))
        engine.dispose()

    def new_sender(self, **changes) -> Sender:
        return Sender(ZaloBot(TOKEN, self.zalo.url), gateway=f"http://127.0.0.1:{self.gateway.server_port}", key="key", **changes)

    def person(self, name="An", **changes) -> str:
        with Session(engine) as db:
            row = Recipient(id=f"phone-{name}", name=name, chat_id=f"chat-{name}", **{"min_severity": "CRITICAL", "with_photo": True, **changes})
            db.add(row)
            db.commit()
            return row.id

    def arrive(self, payload: dict, now=NOW, seen=None):
        Consumer().process(payload, seen or now, now)

    def sent(self, name="An") -> list:
        return [item.get("text") or "picture" for item in self.zalo.got if item["chat_id"] == f"chat-{name}"]

    def states(self) -> list:
        with Session(engine) as db:
            return [(row.kind, row.status) for row in db.scalars(select(Delivery).order_by(Delivery.id))]

    def test_a_fall_gives_everyone_one_text_and_then_one_picture(self):
        self.person("An"), self.person("Bình")
        for _ in range(2):  # Redis may hand over the same alert twice
            self.arrive(alert())
        self.sender.round(NOW)
        self.sender.round(NOW + timedelta(minutes=1))
        for name in ("An", "Bình"):
            self.assertEqual(["🔴 Người bị ngã. Phòng khách, camera Cửa chính, 21:04:12 ngày 24/12. Hãy kiểm tra ngay.", "picture"], self.sent(name))
        self.assertEqual(["sendMessage", "sendMessage", "sendPhoto", "sendPhoto"], [item["method"] for item in self.zalo.got])
        self.assertEqual({"bytes": len(PICTURE), "jpeg": True}, self.zalo.got[-1]["photo"])

    def test_everyone_gets_only_what_they_asked_for(self):
        self.person("An"), self.person("Bình", min_severity="WARNING", with_photo=False)
        self.arrive(alert(1, severity="WARNING", behavior="PERSON_SITTING", behaviorName="Người đang ngồi"))
        self.arrive(alert(2))
        self.sender.round(NOW)
        self.assertEqual(2, len(self.sent("An")))  # the fall and its picture
        self.assertEqual(["🔴", "🟠"], [item[0] for item in self.sent("Bình")])  # the serious one first, no pictures

    def test_a_failing_picture_never_holds_back_the_text(self):
        self.person()
        PictureHandler.status = 404
        self.arrive(alert())
        self.sender.round(NOW)
        self.assertEqual(1, len(self.sent()))
        self.assertEqual([("TEXT", "SENT"), ("PHOTO", "FAILED")], self.states())
        PictureHandler.status = 503  # the gateway is starting: worth trying again, but not for long
        self.arrive(alert(2, camera="cam-2"))
        self.sender.round(NOW)
        PictureHandler.status = 200
        self.sender.round(NOW + timedelta(minutes=2))
        self.assertEqual("picture", self.sent()[-1])
        self.zalo.fail = {"sendPhoto": 503}
        self.arrive(alert(3, camera="cam-3"))
        self.sender.round(NOW)
        self.zalo.fail = {}
        self.sender.round(NOW + timedelta(minutes=11))
        self.assertEqual([("TEXT", "SENT"), ("PHOTO", "FAILED")], self.states()[-2:])

    def test_messages_wait_while_zalo_is_away_and_survive_a_restart(self):
        self.person()
        self.zalo.fail = {"*": 503}
        self.arrive(alert())
        self.assertFalse(self.sender.round(NOW))
        for seconds in (30, 60, 119):
            self.sender.round(NOW + timedelta(seconds=seconds))
        self.assertEqual([], self.sent())
        self.zalo.fail = {}
        self.new_sender().round(NOW + timedelta(minutes=3))
        self.assertEqual("(Tin gửi muộn) 🔴 Người bị ngã. Phòng khách, camera Cửa chính, 21:04:12 ngày 24/12. Hãy kiểm tra ngay.", self.sent()[0])
        self.assertEqual("picture", self.sent()[1])

    def test_one_unreachable_person_does_not_block_the_others(self):
        self.person("An"), self.person("Bình")
        with Session(engine) as db:
            db.get(Recipient, "phone-An").chat_id = ""  # refused below
            db.commit()
        real = self.sender.bot.send_text

        def send(chat_id, message):
            if not chat_id:
                raise ZaloError("Zalo không cho bot nhắn người này.")
            return real(chat_id, message)
        self.sender.bot.send_text = send
        self.arrive(alert())
        self.sender.round(NOW)
        self.assertEqual(2, len(self.sent("Bình")))
        with Session(engine) as db:
            self.assertEqual("Zalo không cho bot nhắn người này.", db.get(Recipient, "phone-An").problem)
            self.assertIsNone(db.get(Recipient, "phone-Bình").problem)

    def test_old_alerts_are_not_sent(self):
        self.person()
        self.arrive(alert(1, at=NOW - timedelta(minutes=61)))
        self.arrive({key: alert(2)[key] for key in ("event", "alertId", "severity", "title")}, seen=NOW - timedelta(hours=2))
        self.sender.round(NOW)
        self.arrive(alert(3))
        self.sender.round(NOW + timedelta(minutes=61))  # was away for an hour: too late to be useful
        self.assertEqual([], self.sent())
        with Session(engine) as db:
            self.assertEqual(3, len(db.scalars(select(Notification)).all()))  # the bell on the web still has them

    def test_an_event_from_an_older_version_is_still_sent(self):
        self.person()
        self.arrive({key: alert()[key] for key in ("event", "alertId", "severity", "title")})
        self.sender.round(NOW)
        self.assertEqual(["🔴 Người bị ngã - Cửa chính, 21:04:12 ngày 24/12. Hãy kiểm tra ngay."], self.sent())

    def test_repeats_within_five_minutes_become_a_number_in_the_next_message(self):
        self.person(with_photo=False)
        for number, seconds in enumerate((0, 60, 240, 310)):
            at = NOW + timedelta(seconds=seconds)
            self.arrive(alert(number, at=at), at)
            self.sender.round(at)
        self.arrive(alert(9, camera="cam-2"))
        self.sender.round(NOW)
        texts = self.sent()
        self.assertEqual(3, len(texts))  # first, after five minutes, and the other camera
        self.assertNotIn("thêm", texts[0])
        self.assertIn("Đã có thêm 2 lần từ tin trước.", texts[1])
        self.assertNotIn("thêm", texts[2])

    def test_near_the_monthly_limit_only_serious_texts_are_sent(self):
        self.person(min_severity="WARNING")
        sender = self.new_sender(monthly_limit=100)
        with Session(engine) as db:
            for count, at in ((94, NOW), (500, NOW - timedelta(days=40))):  # last month does not count
                for _ in range(count):
                    db.add(Delivery(kind="TEXT", status="SENT", severity="CRITICAL", text="t", occurred_at=at, next_try_at=at, sent_at=at))
            db.commit()
            self.assertEqual(94, usage(db, NOW))
        self.arrive(alert(1))
        self.arrive(alert(2, severity="WARNING", behavior="PERSON_SITTING"))
        self.arrive(alert(3, camera="cam-2"))
        sender.round(NOW)
        self.assertEqual(["🔴", "🔴"], [item[0] for item in self.sent()])

    def test_removing_a_person_or_their_pictures_stops_what_is_waiting(self):
        self.person("An"), self.person("Bình")
        self.arrive(alert())
        self.zalo.fail = {"sendPhoto": 503}
        with Session(engine) as db:
            forget_recipient(db, db.get(Recipient, "phone-An"))
            db.commit()
        self.sender.round(NOW)
        with Session(engine) as db:
            person = db.get(Recipient, "phone-Bình")
            stop_photos(db, person)
            db.commit()
        self.zalo.fail = {}
        self.sender.round(NOW + timedelta(minutes=2))
        self.assertEqual(([], 1), (self.sent("An"), len(self.sent("Bình"))))
        self.assertNotIn("WAITING", [status for _, status in self.states()])
        with Session(engine) as db:
            self.assertEqual(1, usage(db, NOW))

    def test_the_secret_of_the_bot_is_never_written_down(self):
        self.person()
        lines = []
        handler = logging.Handler(logging.DEBUG)
        handler.emit = lambda record: lines.append(logging.Formatter().format(record))
        root = logging.getLogger()
        level = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        self.addCleanup(root.setLevel, level)
        self.addCleanup(root.removeHandler, handler)
        self.arrive(alert())
        self.sender.round(NOW)
        self.zalo.fail = {"*": 500}
        self.arrive(alert(2, camera="cam-2"))
        self.sender.round(NOW)
        nobody = Sender(ZaloBot(TOKEN, "http://127.0.0.1:1"), gateway="", key="key")
        nobody.round(NOW + timedelta(minutes=2))
        broken = Sender(ZaloBot(TOKEN, "http://[broken"), gateway="", key="key")
        broken.round(NOW + timedelta(minutes=4))
        with Session(engine) as db:
            lines += [str(row.error) for row in db.scalars(select(Delivery))] + [str(row.problem) for row in db.scalars(select(Recipient))]
        self.assertTrue(any("Không kết nối được Zalo" in line for line in lines), lines)
        self.assertNotIn("test-only-token", "\n".join(lines))

    def test_without_a_bot_nothing_happens_and_the_bell_still_rings(self):
        self.person()
        self.arrive(alert())
        self.assertTrue(Sender(ZaloBot("", self.zalo.url), gateway="", key="key").round(NOW))
        self.assertEqual([("TEXT", "WAITING")], self.states())


if __name__ == "__main__":
    unittest.main()
