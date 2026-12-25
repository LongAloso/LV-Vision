"""Versions, switching and permissions. Only runs against an empty database made for it:

LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
"""

import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

TEST_DATABASE = os.getenv("LV_TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DATABASE or "postgresql+psycopg://nobody@localhost/none"
os.environ.setdefault("MODEL_DIR", tempfile.mkdtemp())
os.environ.setdefault("DATASET_DIR", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import files, forms, main
from app.auth import bearer
from app.store import engine, purpose_key
from small_models import yolo
from test_probe import picture

DETAILS = {"purpose": "Điện thoại", "learnedFrom": "Bộ ảnh thử", "license": "MIT"}


def model(marker=""):
    return yolo([[32, 32, 20, 10, .9, .1]], marker=marker)


class NameTests(unittest.TestCase):
    def test_one_purpose_however_it_is_typed(self):
        self.assertEqual({"dien-thoai"}, {purpose_key(name) for name in ("Điện thoại", " điện  THOẠI ", "dien-thoai")})
        self.assertEqual("", purpose_key("!?"))


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class ModelTests(unittest.TestCase):
    def setUp(self):
        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA model"))  # fails, on purpose, on a database already in use
        self.addCleanup(self.clean)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, value in (("FOLDER", Path(folder.name)), ("KEEP_FREE_BYTES", 0)):
            patcher = mock.patch.object(files, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.permissions = {"Model.Manage"}

        async def authorize(_token, needed):
            if not self.permissions & needed:
                raise HTTPException(403, "Thiếu quyền")
            return {"userId": "u1", "fullName": "Người thử"}

        patcher = mock.patch("app.auth.authorize", authorize)
        patcher.start()
        self.addCleanup(patcher.stop)
        main.app.dependency_overrides[bearer] = lambda: "token"
        self.addCleanup(main.app.dependency_overrides.clear)
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def clean(self):
        with engine.begin() as db:
            db.execute(text("SET LOCAL lock_timeout = '15s'"))  # a connection somebody kept is an error, not an endless wait
            db.execute(text("DROP SCHEMA model CASCADE"))

    def add(self, content=None, name="best.onnx", **details):
        return self.client.post("/api/models", files={"file": (name, content or model())}, data={**DETAILS, **details})

    def added(self, marker, **details):
        answer = self.add(model(marker), **details)
        self.assertEqual(201, answer.status_code, answer.text)
        return answer.json()

    def states(self):
        return {item["version"]: item["state"] for item in self.client.get("/api/models").json()["items"]}

    def use(self, item):
        return self.client.post(f"/api/models/{item['id']}/use")

    def test_versions_count_up_within_one_purpose(self):
        first = self.added("a", foundPercent="81.5", rightPercent="92")
        self.assertEqual(("Điện thoại", 1, "WAITING", ["phone", "book"], 81.5, 92.0, "Người thử", False), tuple(
            first[key] for key in ("purposeName", "version", "state", "classes", "foundPercent", "rightPercent", "createdBy", "fileMissing")))
        second, other = self.added("b", purpose="điện  thoại"), self.added("a", purpose="Mũ bảo hộ")
        self.assertEqual((2, "Điện thoại"), (second["version"], second["purposeName"]))
        self.assertEqual((1, None), (other["version"], other["foundPercent"]))

    def test_the_same_file_twice_is_told(self):
        self.added("a")
        answer = self.add(model("a"))
        self.assertEqual((409, "File này đã có sẵn: Điện thoại, bản 1."), (answer.status_code, answer.json()["message"]))

    def test_what_is_wrong_is_said_in_words_and_nothing_is_kept(self):
        for field, answer in {
                ".pt": self.add(name="best.pt"), "ONNX": self.add(b"not a model"), "Dùng để nhận ra": self.add(purpose=" "),
                "Giấy phép": self.add(license=""), "Tìm ra": self.add(foundPercent="101"), "Báo đúng": self.add(rightPercent="cao"),
                "chữ hoặc số": self.add(purpose="?!"), "Chưa chọn file": self.client.post("/api/models", data=DETAILS, files={"other": b"x"})}.items():
            with self.subTest(field):
                self.assertEqual(422, answer.status_code, answer.text)
                self.assertIn(field, answer.json()["message"])
        self.assertEqual(({}, []), (self.states(), list(files.FOLDER.iterdir())))

    def test_only_one_version_is_in_use_and_the_old_one_can_come_back(self):
        one, two = self.added("a"), self.added("b")
        other = self.added("a", purpose="Mũ bảo hộ")
        self.use(other)
        self.assertEqual("ACTIVE", self.use(one).json()["state"])
        switched = self.use(two).json()
        self.assertEqual(("ACTIVE", "Người thử"), (switched["state"], switched["usedBy"]))
        items = {(item["purposeName"], item["version"]): item["state"] for item in self.client.get("/api/models").json()["items"]}
        self.assertEqual({("Điện thoại", 1): "RETIRED", ("Điện thoại", 2): "ACTIVE", ("Mũ bảo hộ", 1): "ACTIVE"}, items)
        self.assertEqual("ACTIVE", self.use(one).json()["state"])

    def test_a_damaged_file_is_never_put_to_use(self):
        one, two = self.added("a"), self.added("b")
        self.use(one)
        files.path_of(two["sha256"]).write_bytes(b"damaged")
        self.assertEqual(409, self.use(two).status_code)
        files.path_of(two["sha256"]).unlink()
        self.assertEqual(409, self.use(two).status_code)
        self.assertEqual({1: "ACTIVE", 2: "WAITING"}, self.states())
        self.assertEqual([True, False], [item["fileMissing"] for item in self.client.get("/api/models").json()["items"]])

    def test_people_acting_at_the_same_moment(self):
        items = [self.added(marker) for marker in "abc"]
        answers = []
        steps = [lambda item=item: answers.append(self.use(item).status_code) for item in items * 3]
        steps += [lambda marker=marker: answers.append(self.add(model(marker)).status_code) for marker in "dede"]
        threads = [threading.Thread(target=step) for step in steps]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([200] * 9 + [201] * 2 + [409] * 2, sorted(answers))
        states = self.states()
        self.assertEqual([1, 2, 3, 4, 5], sorted(states))
        self.assertEqual(1, list(states.values()).count("ACTIVE"))

    def test_the_version_in_use_cannot_be_deleted_and_shared_files_stay(self):
        one, elsewhere = self.added("a"), self.added("a", purpose="Mũ bảo hộ")
        self.use(one)
        self.assertEqual(409, self.client.delete(f"/api/models/{one['id']}").status_code)
        self.assertEqual(204, self.client.delete(f"/api/models/{elsewhere['id']}").status_code)
        self.assertTrue(files.is_intact(one["sha256"]))
        two = self.added("b")
        self.use(two)
        self.assertEqual(204, self.client.delete(f"/api/models/{one['id']}").status_code)
        self.assertFalse(files.path_of(one["sha256"]).exists())
        self.assertEqual(404, self.client.delete(f"/api/models/{one['id']}").status_code)

    def test_trying_on_a_picture(self):
        item = self.added("a")
        attempt = lambda **data: self.client.post(f"/api/models/{item['id']}/try", files={"file": ("a.jpg", picture())}, data=data)
        self.assertEqual(["phone"], [box["name"] for box in attempt().json()["boxes"]])
        self.assertEqual([], attempt(confidence="0.95").json()["boxes"])
        for wrong in ("0", "2", "nan", "nhiều"):
            self.assertEqual(422, attempt(confidence=wrong).status_code, wrong)
        self.assertEqual(404, self.client.post("/api/models/nothing/try", files={"file": ("a.jpg", picture())}).status_code)

    def test_without_the_right_nothing_is_even_received(self):
        item = self.added("a")
        for permissions, reading in ((set(), 403), ({"Model.Read"}, 200), ({"Behavior.Manage"}, 403)):
            self.permissions = permissions
            self.assertEqual(reading, self.client.get("/api/models").status_code)
            with mock.patch.object(main.Request, "form", side_effect=AssertionError("received")):
                self.assertEqual([403, 403, 403, 403], [answer.status_code for answer in (
                    self.add(model("b")), self.use(item), self.client.delete(f"/api/models/{item['id']}"),
                    self.client.post(f"/api/models/{item['id']}/try", files={"file": b"x"}))])

    def test_a_file_that_is_too_large_or_of_unknown_size_is_not_received(self):
        with mock.patch.object(files, "MAX_MODEL_BYTES", 10), mock.patch.object(forms, "FORM_ROOM", 100), \
                mock.patch.object(main.Request, "form", side_effect=AssertionError("received")):
            self.assertEqual(413, self.add().status_code)
            self.assertEqual(411, self.client.post("/api/models", content=iter([b"x"])).status_code)


if __name__ == "__main__":
    unittest.main()
