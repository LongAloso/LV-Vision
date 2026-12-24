import types
import unittest

from service_imports import MISSING, SKIP_REASON
from test_duplicates import person

if not MISSING:
    import numpy as np

    from app.domain.episode import Observation, Episodes
    from app.domain.tracker import PersonTracker
    from app.inference.detector import PoseDetector


class Tensor:
    """The two calls the detector makes on a model result."""

    def __init__(self, values) -> None:
        self.values = np.array(values, dtype=float)

    def cpu(self):
        return self

    def numpy(self):
        return self.values


class Model:
    def __init__(self, people) -> None:
        self.people = people

    def predict(self, _frame, _min_confidence):
        joints = [[[x, y, 0.9 if x or y else 0.0] for x, y in item[0]] for item in self.people]
        boxes = [[500, 300, 700, 300 + item[1]] for item in self.people]
        return types.SimpleNamespace(
            boxes=types.SimpleNamespace(xyxy=Tensor(boxes), conf=Tensor([item[2] for item in self.people])),
            keypoints=types.SimpleNamespace(data=Tensor(joints)))


@unittest.skipIf(MISSING, SKIP_REASON)
class DetectorTests(unittest.TestCase):
    def scores(self, people):
        return [item.confidence for item in PoseDetector(Model(people)).infer(None)]

    def test_one_person_with_two_boxes_is_one_detection(self):
        self.assertEqual([0.55], self.scores([person(score=0.48), person(dx=5, height=410, score=0.55)]))

    def lying(self, shift=0, height=170):
        """Shoulders, hips, knees and ankles in one line on the floor, in a wide box."""
        joints = [(0, 0)] * 17
        for index, x in ((5, 100), (6, 105), (11, 250), (12, 255), (13, 380), (14, 385), (15, 500), (16, 505)):
            joints[index] = (x + shift, 400 + index)
        return joints, height

    def found_lying(self, *people):
        model = Model([(joints, height, .9 - .1 * index) for index, (joints, height) in enumerate(people)])
        predict = model.predict
        def wide(*args):
            result = predict(*args)
            result.boxes.xyxy.values[:, 0], result.boxes.xyxy.values[:, 2] = 60, 560
            return result
        model.predict = wide
        return PoseDetector(model).infer(None)

    def test_someone_flat_on_the_floor_is_lying(self):
        self.assertEqual(["LYING"], [item.posture for item in self.found_lying(self.lying())])

    def test_one_lying_person_with_two_boxes_is_one_detection(self):
        # 40 px apart is a quarter of the box's height, but a twelfth of the body's length.
        self.assertEqual(1, len(self.found_lying(self.lying(), self.lying(shift=40))))

    def test_a_turned_close_up_is_read_in_places_of_the_whole_frame(self):
        lying = {5: (420, 500), 6: (420, 520), 11: (540, 505), 12: (540, 525), 15: (690, 510), 16: (690, 530)}
        standing = {5: (540, 350), 6: (560, 350), 11: (542, 470), 12: (558, 470), 15: (545, 650), 16: (555, 650)}
        for clockwise in (False, True):
            found, shapes = self.close_up(lying, clockwise)
            self.assertEqual("LYING", found.posture)
            self.assertEqual([420, 500, 270, 30], found.bbox)
            self.assertEqual({index: list(spot) for index, spot in lying.items()},
                             {index: joint for index, joint in enumerate(found.skeleton) if any(joint)})
            self.assertEqual([(400, 400, 3)], shapes)
            self.assertIsNone(self.close_up(standing, clockwise)[0])

    def close_up(self, spots, clockwise):
        frame, shapes = np.zeros((720, 1280, 3), np.uint8), []
        for index, (x, y) in spots.items():
            frame[y, x] = index  # find the joints again in whatever picture the model is given

        def predict(picture, _confidence):
            shapes.append(picture.shape)
            joints = [[0.0, 0.0, 0.0] for _ in range(17)]
            for index in spots:
                (v, u), = np.argwhere(picture[:, :, 0] == index)
                joints[index] = [u, v, .9]
            across, down = zip(*[joint[:2] for joint in joints if joint[2]])
            return types.SimpleNamespace(
                boxes=types.SimpleNamespace(xyxy=Tensor([[min(across), min(down), max(across), max(down)]]),
                                            conf=Tensor([.8])),
                keypoints=types.SimpleNamespace(data=Tensor([joints])))
        detector = PoseDetector(types.SimpleNamespace(predict=predict))
        return detector.find_lying(frame, [450, 420, 200, 160], clockwise), shapes

    def test_a_close_up_outside_the_picture_finds_nobody(self):
        self.assertIsNone(PoseDetector(Model([])).find_lying(np.zeros((72, 128, 3), np.uint8), [900, 900, 9, 9], True))

    def test_two_people_are_two_detections(self):
        self.assertEqual([0.48, 0.55], self.scores([person(score=0.48), person(dx=300, score=0.55)]))

    def reports(self, people, seconds=30):
        detector, tracker, episodes, found = PoseDetector(Model(people)), PersonTracker(), Episodes(), []
        for now in (step / 5 for step in range(seconds * 5)):
            seen = detector.infer(None)
            ids = tracker.update([(item.bbox, item.confidence) for item in seen], now)
            for report in episodes.update([Observation(track, item.bbox, item.posture == "SITTING")
                                           for track, item in zip(ids, seen)], now):
                episodes.mark_reported(report.episode_id, now)
                found.append(report.track_id)
        return found

    def test_one_seated_person_with_two_boxes_is_reported_once(self):
        self.assertEqual(1, len(self.reports([person(score=0.6), person(dx=5, height=410, score=0.55)])))

    def test_two_seated_people_are_reported_separately(self):
        self.assertEqual(2, len(self.reports([person(score=0.6), person(dx=300, score=0.55)])))


if __name__ == "__main__":
    unittest.main()
