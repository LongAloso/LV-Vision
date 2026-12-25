"""Orders for the training computer, what it may see, and the exams afterwards. Needs an empty database, see test_datasets.py."""

import io
import os
import threading
import time
import unittest
import zipfile
from unittest import mock

import test_datasets
from app import jobs, pictures, trainings
from app.scoring import best_confidence
from app.store import CHECK, EXAM, LEARN
from small_models import yolo
from test_datasets import box, photo

TEST_DATABASE = test_datasets.TEST_DATABASE
KEY = {"X-Internal-Key": "the-key"}
# Two boxes: the phone, surely; and with little trust a phone where there is none.
LEARNED = "{0: 'Điện thoại', 1: 'Sách'}"


class ConfidenceTests(unittest.TestCase):
    def shot(self, *sure, real=1):
        return [box(0, 0, 10, 10)] * real, [box(0, 0, 10, 10, by="AI", confidence=sure[0]),
                                            *(box(50, 50, 60, 60, by="AI", confidence=value) for value in sure[1:])]

    def test_wrong_boxes_push_it_up_and_missed_things_pull_it_down(self):
        self.assertEqual(.45, best_confidence([self.shot(.9, .4), self.shot(.6, .3)], [0])["confidence"])
        self.assertEqual(.05, best_confidence([self.shot(.9), self.shot(.08)], [0])["confidence"])

    def test_nothing_to_choose_by(self):
        self.assertEqual(.25, best_confidence([([], [])], [0])["confidence"])


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class TrainingTests(test_datasets.ReleaseTests):
    def setUp(self):
        for patcher in (mock.patch.dict(os.environ, {"INTERNAL_API_KEY": "the-key"}), mock.patch.object(trainings, "_seen", {})):
            patcher.start()
            self.addCleanup(patcher.stop)
        super().setUp()
        self.set = self.dataset()
        self.approved(self.set, ["a", "a", "a", "a", "b", "c"])
        self.made = self.release(self.set)

    def start(self, **changes):
        return self.client.post("/api/trainings", json={"releaseId": self.made["id"], "purpose": "Điện thoại", "size": 416,
                                                        "rounds": 3, **changes})

    def turn(self, training=None, step="IDLE", **more):
        answer = self.client.post("/internal/trainings/turn", headers=KEY, json={"card": "GTX", "training": training, "step": step, **more})
        self.assertEqual(200, answer.status_code, answer.text)
        return answer.json()

    def look_at(self, index=0):
        return self.client.get("/api/trainings").json()["items"][index]

    def act(self, item, what):
        return self.client.post(f"/api/trainings/{item['id']}/{what}")

    def deliver(self, item, content):
        return self.client.post(f"/internal/trainings/{item['id']}/model", content=content, headers=KEY)

    def finished(self):
        for _ in range(300):
            if (item := self.look_at())["state"] not in ("EXAMINING", "RUNNING"):
                return item
            time.sleep(.1)
        self.fail(f"still going: {item}")

    def test_from_order_to_model(self):
        self.assertFalse(self.client.get("/api/trainings").json()["worker"]["on"])
        self.assertEqual("WAIT", self.turn()["do"])
        self.assertEqual({"on": True, "card": "GTX"}, self.client.get("/api/trainings").json()["worker"])
        item = self.start().json()
        self.assertEqual("WAITING", item["state"])
        answer = self.turn()
        self.assertEqual(("WORK", item["id"], ["Điện thoại", "Sách"], 416, 3, [item["id"]]), (
            answer["do"], *(answer["work"][key] for key in ("id", "classes", "size", "rounds")), answer["keep"]))
        rounds = [{"round": 1, "seconds": 60, "score": .31}]
        self.assertEqual("WORK", self.turn(item["id"], "LEARNING", rounds=rounds, share=.5, speed=20.5, batch=12)["do"])
        shown = self.look_at()
        self.assertEqual(("RUNNING", "LEARNING", rounds, .5, 90), tuple(shown[key] for key in ("state", "step", "rounds", "share", "secondsLeft")))
        model = yolo([[32, 32, 20, 10, .9, .1]], names=LEARNED)
        first, again = self.deliver(item, model), self.deliver(item, model)  # the answer to the first one was lost
        self.assertEqual((200, first.json()), (again.status_code, again.json()))
        self.assertEqual("DROP", self.turn(item["id"], "SENDING")["do"])
        done = self.finished()
        self.assertEqual(("DONE", None, first.json()["modelId"]), tuple(done[key] for key in ("state", "problem", "modelId")))
        self.assertEqual((100, 100), (done["exam"]["foundPercent"], done["exam"]["rightPercent"]))
        self.assertIsNone(done["before"])
        [version] = self.client.get("/api/models").json()["items"]
        self.assertEqual(("WAITING", "Điện thoại", "Điện thoại ở nhà, bản chốt 1", "Người thử"),
                         tuple(version[key] for key in ("state", "purposeName", "learnedFrom", "createdBy")))
        self.assertEqual(100, version["exam"]["foundPercent"])

    def test_compared_with_the_version_in_use_which_stays_in_use(self):
        """The version in use calls the same thing by its own number, and finds it nowhere near."""
        old = self.add(yolo([[10, 10, 5, 5, .1, .9]], names="{0: 'Bút', 1: 'điện thoại'}")).json()
        self.use(old)
        item = self.start().json()
        self.turn()
        self.deliver(item, yolo([[32, 32, 20, 10, .9, .1]], names=LEARNED))
        done = self.finished()
        self.assertEqual((100, 0, "Điện thoại, bản 1"), (done["exam"]["foundPercent"], done["before"]["foundPercent"], done["before"]["modelName"]))
        self.assertEqual({1: "ACTIVE", 2: "WAITING"}, {model["version"]: model["state"] for model in self.client.get("/api/models").json()["items"]})

    def test_the_confidence_is_chosen_without_the_exam(self):
        # Right in the check part, but a doubtful second box is wrong there. In the exam part everything is elsewhere.
        shots = {shot["source"]: shot for shot in self.look(self.set)}
        self.review(shots["b"], [box(220, 270, 420, 370)])
        self.review(shots["c"], [box(0, 0, 200, 100)])
        self.made = self.release(self.set)
        item = self.start().json()
        self.turn()
        self.deliver(item, yolo([[32, 32, 20, 10, .9, .1], [10, 5, 20, 10, .4, .1]], names=LEARNED))
        done = self.finished()
        self.assertEqual((.45, 0), (done["exam"]["confidence"], done["exam"]["foundPercent"]))

    def test_the_score_of_each_source(self):
        self.approved(self.set, ["c", "d", "d"], 40)
        shots = [shot for shot in self.look(self.set) if shot["source"] == "c"]
        self.review(shots[1], [box(0, 0, 200, 100)])
        self.made = self.release(self.set)
        item = self.start().json()
        self.turn()
        self.deliver(item, yolo([[32, 32, 20, 10, .9, .1]], names=LEARNED))
        self.assertEqual([("c", 2, 2, 1, 50)], [tuple(source[key] for key in ("name", "pictures", "real", "found", "foundPercent"))
                                               for source in self.finished()["exam"]["sources"]])

    def test_the_training_computer_never_sees_the_exam(self):
        item = self.start().json()
        self.turn()
        answer = self.client.get(f"/internal/trainings/{item['id']}/pictures", headers=KEY)
        names = zipfile.ZipFile(io.BytesIO(answer.content)).namelist()
        self.assertEqual({"train": 4, "val": 1}, {part: sum(name.startswith(f"images/{part}/") for name in names) for part in ("train", "val")})
        self.assertFalse([name for name in names if "test" in name or name == "sources.json"], names)

    def test_only_with_the_key_and_only_with_the_right(self):
        item = self.start().json()
        for headers in ({}, {"X-Internal-Key": "wrong"}, {"Authorization": "Bearer x"}):
            for answer in (self.client.post("/internal/trainings/turn", json={"step": "IDLE"}, headers=headers),
                           self.client.get(f"/internal/trainings/{item['id']}/pictures", headers=headers),
                           self.client.post(f"/internal/trainings/{item['id']}/model", content=b"x", headers=headers)):
                self.assertEqual(403, answer.status_code)
        with mock.patch.dict(os.environ, {"INTERNAL_API_KEY": ""}):  # not set up: closed, not open
            self.assertEqual(403, self.client.post("/internal/trainings/turn", json={"step": "IDLE"}, headers={"X-Internal-Key": ""}).status_code)
        self.permissions = {"Model.Read"}
        self.assertEqual(200, self.client.get("/api/trainings").status_code)
        self.assertEqual({403}, {answer.status_code for answer in (self.start(), *(self.act(item, what) for what in ("pause", "resume", "stop")))})
        self.permissions = {"Camera.Manage"}
        self.assertEqual(403, self.client.get("/api/trainings").status_code)

    def test_one_at_a_time_even_when_asked_at_once(self):
        answers = []
        threads = [threading.Thread(target=lambda: answers.append(self.start().status_code)) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([201] + [409] * 4, sorted(answers))
        self.assertEqual(409, self.client.delete(f"/api/datasets/{self.set}").status_code)
        self.act(self.look_at(), "stop")
        self.assertEqual(201, self.start().status_code)

    def test_pausing_going_on_and_stopping(self):
        item = self.start().json()
        self.turn()
        self.turn(item["id"], "LEARNING", share=.2)
        self.assertEqual(("RUNNING", True), tuple(self.act(item, "pause").json()[key] for key in ("state", "pausing")))
        self.assertEqual("PAUSE", self.turn(item["id"], "LEARNING", share=.9)["do"])  # until the round is done
        self.turn(item["id"], "PAUSED", rounds=[{"round": 1, "seconds": 9, "score": .1}])
        self.assertEqual(("PAUSED", False), tuple(self.look_at()[key] for key in ("state", "pausing")))
        answer = self.turn()
        self.assertEqual(("WAIT", [item["id"]]), (answer["do"], answer["keep"]))  # its files are still needed
        self.assertEqual("WAITING", self.act(item, "resume").json()["state"])
        self.assertEqual("WORK", self.turn()["do"])
        self.assertEqual(1, len(self.look_at()["rounds"]))
        self.assertEqual("STOPPED", self.act(item, "stop").json()["state"])
        answer = self.turn(item["id"], "LEARNING")
        self.assertEqual(("DROP", []), (answer["do"], answer["keep"]))
        self.assertEqual("STOPPED", self.look_at()["state"])
        self.assertEqual([409, 409, 409], [self.act(item, what).status_code for what in ("pause", "resume", "stop")])

    def test_pausing_while_the_training_computer_is_away(self):
        item = self.start().json()
        self.turn()
        with mock.patch.object(trainings, "AWAY_SECONDS", 0):
            self.assertEqual("PAUSED", self.act(item, "pause").json()["state"])
        self.assertEqual("PAUSE", self.turn(item["id"], "LEARNING")["do"])  # it was only out of reach
        self.assertEqual("PAUSED", self.look_at()["state"])

    def test_a_training_computer_that_started_again_gets_its_work_back(self):
        item = self.start().json()
        self.turn()
        self.turn(item["id"], "LEARNING", rounds=[{"round": 1, "seconds": 9, "score": .1}])
        self.assertEqual(("WORK", item["id"]), (lambda answer: (answer["do"], answer["work"]["id"]))(self.turn()))
        self.assertEqual(1, len(self.look_at()["rounds"]))

    def test_without_a_card_it_gets_no_work(self):
        self.start()
        self.assertEqual("WAIT", self.turn(card=None)["do"])
        self.assertEqual({"on": True, "card": None}, self.client.get("/api/trainings").json()["worker"])

    def test_it_waits_while_the_ai_looks_at_pictures(self):
        self.assertFalse(self.turn()["hold"])
        with mock.patch.object(jobs.files, "look_through", side_effect=lambda *_: time.sleep(1) or iter(())):
            self.picture(self.set, 90)
            model = self.add(yolo([[32, 32, 20, 10, .9, .1]])).json()
            self.client.post(f"/api/datasets/{self.set}/label", json=self.order(model))
            self.assertTrue(self.turn()["hold"])

    def test_what_went_wrong_is_told(self):
        item = self.start().json()
        self.turn()
        self.assertEqual("DROP", self.turn(item["id"], "FAILED", problem="Card đồ họa hết bộ nhớ.")["do"])
        self.assertEqual(("FAILED", "Card đồ họa hết bộ nhớ."), tuple(self.look_at()[key] for key in ("state", "problem")))
        item = self.start().json()
        self.turn()
        self.assertEqual(422, self.deliver(item, b"no model").status_code)
        self.assertEqual(422, self.deliver(item, yolo([[1, 1, 1, 1, .1]], names="{0: 'Bút'}")).status_code)  # not what was asked for
        self.assertEqual("RUNNING", self.look_at()["state"])
        self.assertEqual([], self.client.get("/api/models").json()["items"])

    def test_an_exam_that_is_stopped_leaves_the_model_there(self):
        item = self.start().json()
        self.turn()
        with mock.patch.object(jobs.files, "look_through", side_effect=lambda *_: time.sleep(.5) or iter(())):
            self.deliver(item, yolo([[32, 32, 20, 10, .9, .1]], names=LEARNED))
            stopped = self.act(item, "stop").json()
        self.assertEqual("DONE", stopped["state"])
        self.assertIn("Chưa chấm", stopped["problem"])
        self.assertEqual(1, len(self.client.get("/api/models").json()["items"]))
        time.sleep(1)
        self.assertIsNone(self.client.get("/api/jobs/running").json()["job"])

    def test_what_cannot_be_learned_from_is_said(self):
        empty = self.dataset(name="Trống")
        self.approved(empty, ["a", "b", "c"], boxes=())
        made = self.release(empty)
        self.assertIn("chưa có khung", self.start(releaseId=made["id"]).json()["message"])
        for wrong, status in (({"releaseId": "x"}, 404), ({"size": 500}, 422), ({"rounds": 0}, 422), ({"rounds": 301}, 422), ({"purpose": "?!"}, 422)):
            self.assertEqual(status, self.start(**wrong).status_code, wrong)


# The cases inherited from ReleaseTests run in their own file.
for name in [name for name in dir(test_datasets.ReleaseTests) if name.startswith("test_")]:
    setattr(TrainingTests, name, None)
del name

if __name__ == "__main__":
    unittest.main()
