"""Only somebody who was given the code gets the alerts. Needs the packages in requirements.txt.

The database tests only run against an empty database made for them:
LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
Nothing is sent to Zalo: a stand-in on this computer answers.
"""

import os
import sys
import threading
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

TEST_DATABASE = os.getenv("LV_TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DATABASE or "postgresql+psycopg://nobody@localhost/none"
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

import app.auth as auth
import app.main as main
from app.pairing import Pairing
from app.store import Delivery, Recipient, engine, initialize, now_utc
from app.zalo import ZaloBot
from fake_zalo import TOKEN, FakeZalo

WANTED = {"name": "Mẹ", "minSeverity": "WARNING", "withPhoto": False}


class Phones(unittest.TestCase):
    def setUp(self):
        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA notification"))  # fails, on purpose, on a database already in use
        self.addCleanup(self.drop)
        initialize()
        self.zalo = FakeZalo()
        threading.Thread(target=self.zalo.serve_forever, daemon=True).start()
        self.addCleanup(self.zalo.server_close)
        self.addCleanup(self.zalo.shutdown)
        self.pairing = Pairing(ZaloBot(TOKEN, self.zalo.url), poll_seconds=1)
        self.addCleanup(self.pairing.cancel)

    def drop(self):
        with engine.begin() as db:
            db.execute(text("DROP SCHEMA notification CASCADE"))
        engine.dispose()

    def people(self) -> list:
        with Session(engine) as db:
            return [(row.name, row.chat_id, row.min_severity, row.with_photo) for row in db.scalars(select(Recipient))]

    def said(self, chat_id, words, **changes) -> dict:
        self.zalo.say(chat_id, words, **changes)
        return self.zalo.updates.pop()

    def begin(self) -> str:
        """Start without the thread, so that each test hands over the messages itself."""
        return self.pairing.begin("Mẹ", "WARNING", False, now_utc())


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class PairingTests(Phones):
    def test_the_right_code_adds_the_phone_and_says_so(self):
        code = self.pairing.start("Mẹ", "WARNING", False)["code"]
        self.assertRegex(code, r"^\d{6}$")
        self.zalo.say("chat-1", f" {code} ")
        for _ in range(60):
            if self.pairing.state()["state"] == "PAIRED":
                break
            time.sleep(.1)
        self.assertEqual("PAIRED", self.pairing.state()["state"])
        self.assertNotIn("code", self.pairing.state())
        self.assertEqual([("Mẹ", "chat-1", "WARNING", False)], self.people())
        with Session(engine) as db:
            self.assertIn("Mẹ", db.scalars(select(Delivery.text)).one())

    def test_a_code_works_once(self):
        code = self.begin()
        self.pairing.hear(self.said("chat-1", code), now_utc())
        self.pairing.hear(self.said("chat-2", code), now_utc())
        self.assertEqual(["chat-1"], [row[1] for row in self.people()])

    def test_wrong_and_late_codes_are_refused(self):
        code = self.begin()
        wrong = f"{(int(code) + 1) % 1_000_000:06}"
        for words in (wrong, "xin chào", "", code + "1", code[:5]):
            self.pairing.hear(self.said("chat-1", words), now_utc())
        self.assertEqual("WAITING", self.pairing.state()["state"])
        self.pairing.hear(self.said("chat-1", code), now_utc() + timedelta(minutes=5, seconds=1))
        self.assertEqual(([], "EXPIRED"), (self.people(), self.pairing.state()["state"]))

    def test_five_wrong_codes_end_it(self):
        code = self.begin()
        wrong = f"{(int(code) + 1) % 1_000_000:06}"
        for number in range(5):
            self.pairing.hear(self.said(f"stranger-{number}", wrong), now_utc())
        self.pairing.hear(self.said("chat-1", code), now_utc())
        self.assertEqual(([], "REFUSED"), (self.people(), self.pairing.state()["state"]))

    def test_groups_old_messages_and_other_events_do_not_count(self):
        code = self.begin()
        now = now_utc()
        self.pairing.hear(self.said("group-1", code, chat_type="GROUP"), now)
        self.pairing.hear(self.said("chat-1", code, at=now.timestamp() - 600), now)
        for strange in ({}, {"message": None}, {"message": {"text": code}}, {"event_name": "message.sticker.received", "message": {"chat": {}}}):
            self.pairing.hear(strange, now)
        self.assertEqual(([], "WAITING"), (self.people(), self.pairing.state()["state"]))

    def test_the_same_phone_again_changes_its_settings(self):
        self.pairing.hear(self.said("chat-1", self.begin()), now_utc())
        code = self.pairing.begin("Mẹ yêu", "CRITICAL", True, now_utc())
        self.pairing.hear(self.said("chat-1", code), now_utc())
        self.assertEqual([("Mẹ yêu", "chat-1", "CRITICAL", True)], self.people())

    def test_a_new_code_replaces_the_old_one(self):
        first = self.begin()
        second = self.begin()
        while second == first:
            second = self.begin()
        self.pairing.hear(self.said("chat-1", first), now_utc())
        self.assertEqual([], self.people())

    def test_a_broken_bot_is_explained(self):
        self.zalo.fail = {"getUpdates": 401}
        self.pairing.start("Mẹ", "WARNING", False)
        for _ in range(40):
            if self.pairing.state().get("problem"):
                break
            time.sleep(.1)
        self.assertIn("Mã bí mật", self.pairing.state()["problem"])


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class ApiTests(Phones):
    """The same phones through the web address, with a pretended sign-in."""

    def setUp(self):
        super().setUp()
        self.permissions = ["Alert.Read", "Alert.Manage"]
        original = auth.authorize

        async def pretend(token, needed=auth.READ):
            if not set(self.permissions) & needed:
                raise HTTPException(403, "Thiếu quyền")
            return {"userId": "u"}
        auth.authorize = pretend
        self.addCleanup(setattr, auth, "authorize", original)
        for name, value in (("bot", self.pairing.bot), ("pairing", self.pairing)):
            self.addCleanup(setattr, main, name, getattr(main, name))
            setattr(main, name, value)
        self.client = TestClient(main.app, headers={"Authorization": "Bearer x"})  # not entered: no threads start

    def test_other_services_learn_whether_zalo_refuses_the_bot(self):
        address = "/api/phones/internal/status"
        with mock.patch.dict(os.environ, {"INTERNAL_API_KEY": "inside"}):
            for headers in ({}, {"X-Internal-Key": "wrong"}, {"X-Internal-Key": "khóa".encode()}):
                self.assertEqual(401, self.client.get(address, headers=headers).status_code)
            for code, rejected in ((0, False), (401, True), (503, False)):  # Zalo being away is not a refusal
                self.zalo.fail = {"getMe": code}
                self.assertEqual({"rejected": rejected}, self.client.get(address, headers={"X-Internal-Key": "inside"}).json())
            main.bot = ZaloBot("", self.zalo.url)
            self.assertEqual({"rejected": False}, self.client.get(address, headers={"X-Internal-Key": "inside"}).json())
        with mock.patch.dict(os.environ, {"INTERNAL_API_KEY": ""}):
            self.assertEqual(401, self.client.get(address, headers={"X-Internal-Key": ""}).status_code)

    def test_the_page_shows_bot_people_and_usage_without_secrets(self):
        self.pairing.hear(self.said("chat-1", self.begin()), now_utc())
        body = self.client.get("/api/phones").json()
        self.assertEqual({"ready": True, "name": "Bot thử", "problem": None, "setup": False}, body["bot"])
        self.assertEqual({"sent": 0, "limit": 3000}, body["usage"])
        self.assertEqual([("Mẹ", "WARNING", False, None)],
                         [(row["name"], row["minSeverity"], row["withPhoto"], row["problem"]) for row in body["people"]])
        self.assertNotIn("chat-1", str(body))
        self.assertNotIn("test-only", str(body))
        for code, setup in ((401, True), (503, False)):  # a wrong secret needs a person, a lost connection does not
            self.zalo.fail = {"getMe": code}
            found = self.client.get("/api/phones").json()["bot"]
            self.assertEqual((False, setup), (found["ready"], found["setup"]))
        main.bot = ZaloBot("", self.zalo.url)
        self.assertEqual({"ready": False, "name": None, "problem": "Chưa có bot.", "setup": True}, self.client.get("/api/phones").json()["bot"])
        self.assertEqual(409, self.client.post("/api/phones/pairing", json=WANTED).status_code)

    def test_only_people_who_manage_alerts_may_touch_the_phones(self):
        self.pairing.hear(self.said("chat-1", self.begin()), now_utc())
        with Session(engine) as db:
            person = db.scalars(select(Recipient.id)).one()
        self.permissions = ["Alert.Read"]
        for method, path in (("GET", "phones"), ("POST", "phones/pairing"), ("GET", "phones/pairing"), ("DELETE", "phones/pairing"),
                             ("PATCH", f"phones/{person}"), ("DELETE", f"phones/{person}"), ("POST", f"phones/{person}/test")):
            self.assertEqual(403, self.client.request(method, f"/api/{path}", json=WANTED).status_code, (method, path))
        self.assertEqual(401, TestClient(main.app).get("/api/phones").status_code)
        self.assertEqual(1, len(self.people()))

    def test_change_try_out_and_remove_a_phone(self):
        self.pairing.hear(self.said("chat-1", self.begin()), now_utc())
        person = self.client.get("/api/phones").json()["people"][0]["id"]
        self.assertEqual(200, self.client.patch(f"/api/phones/{person}", json={"withPhoto": True, "minSeverity": "CRITICAL"}).status_code)
        self.assertEqual([("Mẹ", "chat-1", "CRITICAL", True)], self.people())
        for bad in ({"minSeverity": "ALL"}, {"name": ""}, {"name": "x" * 200}):
            self.assertEqual(422, self.client.patch(f"/api/phones/{person}", json=bad).status_code, bad)
        for _ in range(2):  # a second try is a second message
            self.assertEqual(202, self.client.post(f"/api/phones/{person}/test").status_code)
        with Session(engine) as db:
            tests = db.scalars(select(Delivery).where(Delivery.photo.is_not(None))).all()
            self.assertEqual(["sample", "sample"], [row.photo for row in tests])
        self.assertEqual(204, self.client.delete(f"/api/phones/{person}").status_code)
        self.assertEqual([], self.people())
        with Session(engine) as db:
            self.assertEqual({"CANCELLED"}, set(db.scalars(select(Delivery.status))))
        for method, path in (("PATCH", person), ("DELETE", person), ("POST", f"{person}/test")):
            self.assertEqual(404, self.client.request(method, f"/api/phones/{path}", json={}).status_code)


if __name__ == "__main__":
    unittest.main()
