"""Pictures, boxes, automatic labelling, releases and exams. Only runs against an empty database made for it:

LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
"""

import io
import json
import threading
import time
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest import mock

from PIL import Image
from sqlalchemy import event

import test_models  # sets the environment first; its cases are not to be collected here again
from app import forms, jobs, main, pictures, releases
from app.scoring import Score
from app.store import CHECK, EXAM, LEARN
from small_models import yolo

TEST_DATABASE = test_models.TEST_DATABASE

DETAILS = {"name": "Điện thoại ở nhà", "classes": ["Điện thoại", "Sách"], "origin": "Tự chụp", "license": "Của tôi"}
ABOUT = yolo([[32, 32, 20, 10, .9, .1], [10, 32, 10, 10, .1, .3]])  # a phone in the middle, perhaps a book on the left


def photo(shade=0, size=(640, 640), kind="JPEG", **options) -> bytes:
    file = io.BytesIO()
    Image.new("RGB", size, (shade * 13 % 256, shade, 90)).save(file, kind, **options)
    return file.getvalue()


def box(*corners, kind=0, by="PERSON", confidence=None):
    return {"kind": kind, "box": list(corners), "by": by, "confidence": confidence}


class DivideTests(unittest.TestCase):
    def test_parts_come_close_to_their_shares(self):
        sizes = {f"s{index}": 10 for index in range(20)}
        parts = releases.divide(sizes, {})
        self.assertEqual({LEARN: 14, CHECK: 3, EXAM: 3}, {part: list(parts.values()).count(part) for part in releases.SHARES})

    def test_three_sources_fill_three_parts_and_the_largest_is_learned(self):
        self.assertEqual({"big": LEARN, "a": CHECK, "b": EXAM}, releases.divide({"a": 5, "b": 5, "big": 90}, {}))

    def test_a_source_never_changes_its_part(self):
        parts = releases.divide({"old": 500, "a": 1, "b": 1, "c": 1}, {"old": EXAM, "gone": LEARN})
        self.assertEqual((EXAM, {LEARN, CHECK}), (parts["old"], {parts[name] for name in "abc"}))


class ScoreTests(unittest.TestCase):
    def said(self, *corners, kind=0, sure=.9):
        return box(*corners, kind=kind, by="AI", confidence=sure)

    def test_counted_by_hand(self):
        score = Score([0, 1])
        # Two real phones: one found (twice, which counts as one wrong box), one missed. A book where there is none.
        score.add([box(0, 0, 10, 10), box(50, 50, 60, 60)],
                  [self.said(0, 0, 10, 10), self.said(0, 0, 10, 9, sure=.5), self.said(50, 50, 60, 60, kind=1)])
        score.add([], [])
        result = score.result()
        self.assertEqual((2, 1, 3, 50.0, 33.3), tuple(result[key] for key in ("real", "found", "said", "foundPercent", "rightPercent")))
        self.assertEqual([(2, 1, 2), (0, 0, 1)], [(kind["real"], kind["found"], kind["said"]) for kind in result["kinds"]])
        self.assertIsNone(result["kinds"][1]["foundPercent"])

    def test_half_covered_is_the_limit(self):
        for right, found in ((20, 1), (20.1, 0)):  # overlap 10/20 and a little less
            score = Score([0])
            score.add([box(0, 0, 10, 10)], [self.said(0, 0, right, 10)])
            self.assertEqual(found, score.result()["found"], right)

    def test_the_surest_box_takes_the_thing_it_fits_best(self):
        score = Score([0])
        score.add([box(0, 0, 10, 10), box(4, 0, 14, 10)], [self.said(1, 0, 11, 10, sure=.4), self.said(3, 0, 13, 10, sure=.9)])
        self.assertEqual(2, score.result()["found"])


class DatasetCase(test_models.ModelTests):
    """ModelTests brings the database, the rights and the client."""

    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for target, name, value in ((pictures, "FOLDER", Path(folder.name)), (pictures, "KEEP_FREE_BYTES", 0),
                                    (jobs, "LOOK_AGAIN_SECONDS", .1), (jobs, "AT_ONCE", 3)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        super().setUp()

    def dataset(self, **changes):
        answer = self.client.post("/api/datasets", json={**DETAILS, **changes})
        self.assertEqual(201, answer.status_code, answer.text)
        return answer.json()["id"]

    def send(self, dataset, content, source="Phòng khách 24/12"):
        return self.client.post(f"/api/datasets/{dataset}/pictures", files={"file": ("a.jpg", content)}, data={"source": source})

    def picture(self, dataset, shade=0, source="Phòng khách 24/12", **options):
        answer = self.send(dataset, photo(shade, **options), source)
        self.assertEqual((201, False), (answer.status_code, answer.json().get("duplicate")), answer.text)
        return answer.json()["picture"]

    def review(self, picture, boxes=(), state="APPROVED", **changes):
        return self.client.post(f"/api/pictures/{picture['id']}", json={
            "revision": picture["revision"], "state": state, "boxes": list(boxes), **changes})

    def look(self, dataset, query=""):
        return self.client.get(f"/api/datasets/{dataset}/pictures?{query}").json()["items"]

    def counts(self, dataset):
        return self.client.get(f"/api/datasets/{dataset}").json()["counts"]

    def order(self, item, **changes):
        return {"modelId": item["id"], "mapping": {"phone": 0, "book": 1}, "confidence": .25, **changes}

    def wait(self, dataset, kind="labelling"):
        for _ in range(300):
            job = self.client.get(f"/api/datasets/{dataset}").json()[kind]
            job = job[0] if isinstance(job, list) else job
            if job["state"] != "RUNNING":
                return job
            time.sleep(.1)
        self.fail(f"still running: {job}")


# Only the cases below; the ones inherited from ModelTests run in their own file.
for name in [name for name in dir(test_models.ModelTests) if name.startswith("test_")]:
    setattr(DatasetCase, name, None)


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class PictureTests(DatasetCase):
    def test_a_picture_is_kept_as_people_see_it_and_without_its_place(self):
        exif = Image.Exif()
        exif[0x0112], exif[0x010F] = 6, "SECRETPHONE"  # turned a quarter; the maker
        exif.get_ifd(0x8825)[1] = "N"
        dataset = self.dataset()
        kept = self.send(dataset, photo(size=(4000, 1000), exif=exif, comment=b"SECRETNOTE")).json()["picture"]
        self.assertEqual((480, 1920, "NEW", []), (kept["width"], kept["height"], kept["state"], kept["boxes"]))
        for query, longest in (("", 1920), ("?small=true", 320)):
            answer = self.client.get(f"/api/pictures/{kept['id']}/file{query}")
            self.assertEqual("image/jpeg", answer.headers["content-type"])
            self.assertNotIn(b"SECRET", answer.content)
            opened = Image.open(io.BytesIO(answer.content))
            self.assertEqual((longest, {}), (max(opened.size), dict(opened.getexif())))

    def test_the_same_picture_twice_and_what_is_no_picture(self):
        dataset = self.dataset()
        self.picture(dataset)
        self.assertEqual({"duplicate": True}, self.send(dataset, photo()).json())
        self.picture(self.dataset())  # but another dataset may have it
        for wrong in (b"not a picture", b"", photo(kind="GIF"), photo(size=(20, 400)), photo()[:200]):
            self.assertEqual(422, self.send(dataset, wrong).status_code)
        self.assertEqual(422, self.send(dataset, photo(1), " ?! ").status_code)
        self.assertEqual(404, self.send("set-nothing", photo(1)).status_code)
        self.assertEqual(1, self.counts(dataset)["all"])
        self.assertEqual(2, len(list((pictures.FOLDER / dataset).iterdir())))
        self.assertEqual([], list((pictures.FOLDER / ".arriving").iterdir()))

    def test_the_same_picture_from_two_people_at_once(self):
        dataset, answers = self.dataset(), []
        threads = [threading.Thread(target=lambda: answers.append(self.send(dataset, photo()).json()["duplicate"])) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([False] + [True] * 5, sorted(answers))

    def test_no_room_left(self):
        dataset = self.dataset()
        self.picture(dataset)
        with mock.patch.object(pictures, "MAX_TOTAL_BYTES", 10):
            self.assertIn("đã dùng hết", self.send(dataset, photo(1)).json()["message"])
        with mock.patch.object(pictures, "KEEP_FREE_BYTES", 10 ** 18):
            self.assertIn("Ổ đĩa sắp đầy", self.send(dataset, photo(1)).json()["message"])
        with mock.patch.object(pictures, "MAX_PICTURE_BYTES", 10), mock.patch.object(forms, "FORM_ROOM", 10):
            self.assertEqual(413, self.send(dataset, photo(1)).status_code)

    def test_details_are_checked_and_classes_only_grow(self):
        for wrong in ({"name": " "}, {"classes": []}, {"classes": ["Sách", "sach"]}, {"classes": ["?"]}, {"origin": ""}, {"license": ""}):
            self.assertEqual(422, self.client.post("/api/datasets", json={**DETAILS, **wrong}).status_code, wrong)
        dataset = self.dataset()
        change = lambda **changes: self.client.post(f"/api/datasets/{dataset}", json={**DETAILS, **changes})
        self.assertEqual(409, change(classes=["Điện thoại"]).status_code)
        self.assertEqual(["Máy", "Sách", "Bút"], change(classes=[" Máy ", "Sách", "Bút"]).json()["classes"])

    def test_boxes_are_kept_where_they_were_drawn(self):
        picture = self.picture(self.dataset())
        kept = self.review(picture, [box(10.04, 20, 110, 220), box(-5, 600, 50, 900, kind=1, by="AI", confidence=.4)]).json()
        self.assertEqual([[10.0, 20, 110, 220], [0, 600, 50, 640]], [item["box"] for item in kept["boxes"]])
        self.assertEqual(("APPROVED", 2, "Người thử", None, .4), (kept["state"], kept["revision"], kept["reviewedBy"],
                                                                 kept["boxes"][0]["confidence"], kept["boxes"][1]["confidence"]))
        self.assertEqual(kept, self.client.get(f"/api/pictures/{picture['id']}").json())
        for wrong in (box(10, 10, 11, 50), box(700, 10, 800, 50), box(50, 50, 10, 10), box(1, 1, 50, 50, kind=2)):
            self.assertEqual(422, self.review(kept, [wrong]).status_code, wrong)
        raw = json.dumps({"revision": 2, "state": "APPROVED", "boxes": [box(float("nan"), 1, 50, 50)]})
        self.assertEqual(422, self.client.post(f"/api/pictures/{picture['id']}", content=raw,
                                               headers={"content-type": "application/json"}).status_code)

    def test_the_second_of_two_people_is_told(self):
        picture = self.picture(self.dataset())
        self.assertEqual(200, self.review(picture, [box(1, 1, 50, 50)]).status_code)
        answer = self.review(picture)
        self.assertEqual(409, answer.status_code)
        self.assertIn("Người thử", answer.json()["message"])

    def test_filters_and_going_through_in_order(self):
        dataset = self.dataset()
        shots = [self.picture(dataset, shade) for shade in range(0, 5)]
        self.review(shots[1])
        self.review(shots[3], state="UNSURE")
        ids = lambda query: [[shot["id"] for shot in shots].index(item["id"]) for item in self.look(dataset, query)]
        self.assertEqual([[0, 1, 2, 3, 4], [0, 2, 4], [1], [3], []],
                         [ids(f"filter={name}") for name in ("all", "new", "approved", "unsure", "doubt")])
        self.assertEqual([2, 3], ids(f"after={shots[1]['position']}&limit=2"))
        self.assertEqual([2, 3], ids(f"before={shots[4]['position']}&limit=2"))
        self.assertEqual({"all": 5, "new": 3, "approved": 1, "unsure": 1, "doubt": 0, "sources": 1},
                         {key: value for key, value in self.counts(dataset).items() if key != "sizeBytes"})

    def test_deleting_takes_the_files_along(self):
        dataset = self.dataset()
        one, _ = self.picture(dataset, 1), self.picture(dataset, 2)
        self.assertEqual(204, self.client.delete(f"/api/pictures/{one['id']}").status_code)
        self.assertEqual(2, len(list((pictures.FOLDER / dataset).iterdir())))
        self.assertEqual(204, self.client.delete(f"/api/datasets/{dataset}").status_code)
        self.assertFalse((pictures.FOLDER / dataset).exists())
        self.assertEqual((404, 404), (self.client.get(f"/api/datasets/{dataset}").status_code,
                                      self.client.get(f"/api/pictures/{one['id']}/file").status_code))

    def test_rights(self):
        dataset = self.dataset()
        picture, item = self.picture(dataset), self.added("a")
        self.permissions = {"Model.Read"}
        self.assertEqual([200] * 5, [self.client.get(f"/api/{path}").status_code for path in (
            "datasets", f"datasets/{dataset}", f"datasets/{dataset}/pictures", f"pictures/{picture['id']}/file", "jobs/running")])
        with mock.patch.object(main.Request, "form", side_effect=AssertionError("received")):
            answers = [self.client.post("/api/datasets", json=DETAILS), self.client.post(f"/api/datasets/{dataset}", json=DETAILS),
                       self.client.delete(f"/api/datasets/{dataset}"), self.send(dataset, photo(1)), self.review(picture),
                       self.client.delete(f"/api/pictures/{picture['id']}"), self.client.post("/api/jobs/x/stop"),
                       self.client.post(f"/api/datasets/{dataset}/label", json=self.order(item)),
                       self.client.post(f"/api/datasets/{dataset}/releases"), self.client.post("/api/releases/x/download"),
                       self.client.post("/api/releases/x/exams", json=self.order(item))]
        self.assertEqual({403}, {answer.status_code for answer in answers})
        self.permissions = {"Camera.Manage"}
        self.assertEqual([403] * 4, [self.client.get(f"/api/{path}").status_code for path in (
            "datasets", f"datasets/{dataset}", f"datasets/{dataset}/pictures", f"pictures/{picture['id']}/file")])


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class LabelTests(DatasetCase):
    def start(self, dataset, item, **changes):
        return self.client.post(f"/api/datasets/{dataset}/label", json=self.order(item, **changes))

    def test_the_ai_draws_only_where_nobody_has_looked(self):
        dataset, item = self.dataset(), self.add(ABOUT).json()
        shots = [self.picture(dataset, shade) for shade in range(5)]
        self.review(shots[1], [box(1, 1, 50, 50)])
        self.review(shots[2], state="NEW")  # opened, emptied and left
        self.assertEqual(202, self.start(dataset, item).status_code)
        job = self.wait(dataset)
        self.assertEqual(("DONE", 3, 3, "Điện thoại, bản 1"), tuple(job[key] for key in ("state", "done", "total", "modelName")))
        drawn = self.look(dataset)
        self.assertEqual([2, 1, 0, 2, 2], [len(shot["boxes"]) for shot in drawn])
        self.assertEqual([.3, None, None, .3, .3], [shot["doubt"] for shot in drawn])
        self.assertEqual(box(220, 270, 420, 370, by="AI", confidence=.9), drawn[0]["boxes"][0])
        self.assertEqual(3, self.counts(dataset)["doubt"])
        # Once more, surer and phones only: replaces what the AI drew, not what a person did.
        self.start(dataset, item, mapping={"phone": 1}, confidence=.5)
        self.wait(dataset)
        self.assertEqual([[1], [0], [], [1], [1]], [[each["kind"] for each in shot["boxes"]] for shot in self.look(dataset)])
        self.assertEqual(0, self.counts(dataset)["doubt"])

    def slow(self):
        """Pictures are answered one at a time, when the test says so."""
        turn, real = threading.Semaphore(0), jobs.files.look_through
        turn.taken = threading.Event()

        def one_by_one(*arguments):
            turn.taken.set()
            for answer in real(*arguments):
                turn.acquire()
                yield answer
        patcher = mock.patch.object(jobs.files, "look_through", one_by_one)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(turn.release, 100)
        return turn

    def until(self, dataset, done):
        for _ in range(200):
            job = self.client.get(f"/api/datasets/{dataset}").json()["labelling"]
            if job["done"] >= done:
                return job
            time.sleep(.05)
        self.fail(f"stuck: {job}")

    def test_stopping_one_job_at_a_time_and_saving_meanwhile(self):
        dataset, item, turn = self.dataset(), self.add(ABOUT).json(), self.slow()
        shots = [self.picture(dataset, shade) for shade in range(6)]
        job = self.start(dataset, item).json()
        self.assertEqual(409, self.start(dataset, item).status_code)
        self.assertEqual(409, self.client.delete(f"/api/datasets/{dataset}").status_code)
        self.assertEqual(409, self.client.delete(f"/api/models/{item['id']}").status_code)
        self.assertEqual(job["id"], self.client.get("/api/jobs/running").json()["job"]["id"])
        self.assertTrue(turn.taken.wait(30))
        self.assertEqual(200, self.review(shots[1], [box(1, 1, 50, 50)]).status_code)  # the AI is looking at this one
        turn.taken.clear()
        turn.release(3)
        self.assertTrue(turn.taken.wait(30))  # the model is looking at the fourth picture
        self.assertEqual("STOPPED", self.client.post(f"/api/jobs/{job['id']}/stop").json()["state"])
        turn.release(50)
        jobs.worker.stop()
        jobs.worker.start()
        self.assertEqual([2, 1, 2, 0, 0, 0], [len(shot["boxes"]) for shot in self.look(dataset)])
        self.assertIsNone(self.client.get("/api/jobs/running").json()["job"])

    def test_a_restart_goes_on_where_it_stopped(self):
        dataset, item, turn = self.dataset(), self.add(ABOUT).json(), self.slow()
        for shade in range(6):
            self.picture(dataset, shade)
        self.start(dataset, item)
        turn.release(2)
        self.until(dataset, 2)
        threading.Timer(.3, turn.release, [1]).start()
        jobs.worker.stop()
        self.assertEqual("RUNNING", self.client.get(f"/api/datasets/{dataset}").json()["labelling"]["state"])
        turn.release(50)
        jobs.worker.start()
        job = self.wait(dataset)
        self.assertEqual(("DONE", 6, 6), (job["state"], job["done"], job["total"]))
        self.assertEqual([2] * 6, [shot["revision"] for shot in self.look(dataset)])  # each drawn once

    def test_what_cannot_be_done_is_said(self):
        dataset, item = self.dataset(), self.add(ABOUT).json()
        self.assertEqual(409, self.start(dataset, item).status_code)  # no pictures
        self.picture(dataset)
        for wrong, status in (({"mapping": {}}, 422), ({"mapping": {"cat": 0}}, 422), ({"mapping": {"phone": 2}}, 422),
                              ({"confidence": 0}, 422), ({"modelId": "model-x"}, 404)):
            self.assertEqual(status, self.start(dataset, item, **wrong).status_code, wrong)
        main.files.path_of(item["sha256"]).unlink()
        self.start(dataset, item)
        job = self.wait(dataset)
        self.assertEqual(("FAILED", "Model này không còn nữa."), (job["state"], job["problem"]))
        main.files.path_of(item["sha256"]).write_bytes(b"damaged")
        self.start(dataset, item)
        self.assertEqual("FAILED", self.wait(dataset)["state"])

    def test_a_lost_picture_file_does_not_hold_up_the_others(self):
        dataset, item = self.dataset(), self.add(ABOUT).json()
        for shade in range(4):
            self.picture(dataset, shade)
        next(path for path in (pictures.FOLDER / dataset).iterdir() if "small" not in path.name).unlink()
        self.start(dataset, item)
        self.assertEqual("DONE", self.wait(dataset)["state"])
        self.assertEqual([0, 2, 2, 2], sorted(len(shot["boxes"]) for shot in self.look(dataset)))


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class ReleaseTests(DatasetCase):
    def approved(self, dataset, sources, first=0, boxes=(box(220, 270, 420, 370),)):
        for index, source in enumerate(sources):
            self.review(self.picture(dataset, first + index, source), boxes)

    def release(self, dataset, status=201):
        answer = self.client.post(f"/api/datasets/{dataset}/releases")
        self.assertEqual(status, answer.status_code, answer.text)
        return answer.json()

    def unpacked(self, made):
        path = self.client.post(f"/api/releases/{made['id']}/download").json()["path"].replace("/modelservice", "/api")
        answer = self.client.get(path)
        self.assertEqual(404, self.client.get(path).status_code)  # works once
        return zipfile.ZipFile(io.BytesIO(answer.content)), answer.headers["content-disposition"]

    def test_only_approved_pictures_and_no_source_in_two_parts(self):
        dataset = self.dataset()
        self.approved(dataset, ["a", "a", "a", "a", "b"])
        self.review(self.picture(dataset, 50, "c"), state="UNSURE")
        self.assertIn("ít nhất 3 nguồn", self.release(dataset, 409)["message"])
        self.approved(dataset, ["c"], 60, boxes=())
        made = self.release(dataset)
        self.assertEqual({LEARN: (4, [4, 0]), CHECK: (1, [1, 0]), EXAM: (1, [0, 0])},
                         {part: (count["pictures"], count["boxes"]) for part, count in made["parts"].items()})
        self.assertEqual({"part": EXAM, "kinds": [0, 1]}, made["lacking"][-1])
        # More pictures later: the exam stays the exam, and nothing of it is ever learned from.
        self.approved(dataset, ["c", "c", "C ", "d"], 70)
        later = self.release(dataset)
        self.assertEqual((2, 4, 1), (later["number"], later["parts"][EXAM]["pictures"], later["parts"][EXAM]["sources"]))
        for release in (made, later):
            archive, _ = self.unpacked(release)
            sources, parts = json.loads(archive.read("sources.json")), {}
            for name in archive.namelist():
                if name.startswith("images/"):
                    parts.setdefault(sources[Path(name).stem].strip().lower(), set()).add(name.split("/")[1])
            self.assertTrue(all(len(where) == 1 for where in parts.values()), parts)
            self.assertEqual({"test"}, parts["c"])

    def test_the_download_is_what_yolo_reads(self):
        dataset = self.dataset(classes=["Điện thoại", 'Sách "hay"'])
        self.approved(dataset, ["a", "b", "c"], boxes=[box(0, 0, 320, 160, kind=1)])
        made = self.release(dataset)
        archive, name = self.unpacked(made)
        self.assertIn('filename="dien-thoai-o-nha-ban-1.zip"', name)
        self.assertIsNone(archive.testzip())
        images = sorted(name for name in archive.namelist() if name.startswith("images/"))
        self.assertEqual(["test", "train", "val"], [name.split("/")[1] for name in images])
        for name in images:
            self.assertEqual("1 0.250000 0.125000 0.500000 0.250000\n", archive.read(
                name.replace("images", "labels").replace(".jpg", ".txt")).decode())
            self.assertEqual((640, 640), Image.open(io.BytesIO(archive.read(name))).size)
        self.assertEqual("path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: \"Điện thoại\"\n"
                         "  1: \"Sách \\\"hay\\\"\"\n", archive.read("data.yaml").decode())

    def test_a_release_does_not_change_afterwards(self):
        dataset = self.dataset()
        self.approved(dataset, ["a", "b", "c"])
        made = self.release(dataset)
        for picture in self.look(dataset):
            self.review(picture, [])
        self.client.delete(f"/api/pictures/{self.look(dataset)[0]['id']}")
        self.client.post(f"/api/datasets/{dataset}", json={**DETAILS, "classes": ["Khác", "Sách"]})
        archive, _ = self.unpacked(made)
        self.assertEqual(3, sum(len(archive.read(name)) > 5 for name in archive.namelist() if name.startswith("labels/")))
        self.assertIn("Điện thoại", archive.read("data.yaml").decode())

    def test_a_slow_download_does_not_hold_the_database(self):
        dataset = self.dataset()
        self.approved(dataset, ["a", "b", "c"])
        made = self.release(dataset)
        with releases.Session(releases.engine) as db:
            row = db.get(releases.Release, made["id"])
        held, me = [], threading.get_ident()  # only this thread: the worker looks into the database whenever it likes
        def taken(*_): held.append(1) if threading.get_ident() == me else None
        def given_back(*_): held.pop() if threading.get_ident() == me else None
        for name, note in (("checkout", taken), ("checkin", given_back)):
            event.listen(releases.engine, name, note)
            self.addCleanup(event.remove, releases.engine, name, note)
        with closing(releases.packed(row, {})) as pieces:  # closed also when this fails, or the clean-up would wait forever
            next(pieces)
            self.assertEqual([], held)
            self.assertGreater(len(list(pieces)), 1)

    def test_an_expired_or_invented_address_gives_nothing(self):
        dataset = self.dataset()
        self.approved(dataset, ["a", "b", "c"])
        made = self.release(dataset)
        with mock.patch.object(releases, "TICKET_SECONDS", -1):
            path = self.client.post(f"/api/releases/{made['id']}/download").json()["path"].replace("/modelservice", "/api")
        self.assertEqual([404, 404], [self.client.get(path).status_code, self.client.get("/api/downloads/abc").status_code])

    def test_an_exam_uses_the_exam_part_and_shows_at_the_model(self):
        dataset, item = self.dataset(), self.add(ABOUT).json()
        self.approved(dataset, [*"aaaaabbbb"], boxes=[])
        self.approved(dataset, ["c", "c"], 20)  # where the model says it is
        self.approved(dataset, ["c"], 30, boxes=[box(0, 0, 100, 100)])  # and once elsewhere
        made = self.release(dataset)
        begin = lambda **changes: self.client.post(f"/api/releases/{made['id']}/exams", json=self.order(item, **changes))
        self.assertEqual(202, begin(mapping={"phone": 0}).status_code)
        exam = self.wait(dataset, "exams")
        self.assertEqual(("DONE", 3, 3), (exam["state"], exam["done"], exam["total"]))
        self.assertEqual((3, 2, 3, 66.7, 66.7), tuple(exam["result"][key] for key in ("real", "found", "said", "foundPercent", "rightPercent")))
        shown = self.client.get("/api/models").json()["items"][0]
        self.assertEqual((None, 66.7, 1, DETAILS["name"]), (shown["foundPercent"], shown["exam"]["foundPercent"],
                                                          shown["exam"]["release"], shown["exam"]["dataset"]))
        begin()  # books too: three more boxes, none of them right
        self.assertEqual(33.3, self.wait(dataset, "exams")["result"]["rightPercent"])


if __name__ == "__main__":
    unittest.main()
