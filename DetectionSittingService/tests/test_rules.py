import unittest

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import numpy as np

    from app.application.scenario_runtime import active_scenarios, confirm_seconds
    from app.domain.rules import RULES
    from app.inference.detector import PoseDetection
    from app.streaming.latest_frame import Frame
    from app.streaming.reader import StreamWorker
    from app.application import detection_pipeline
    from unittest import mock

# A square on the floor. People stand 200 px tall, so someone just behind it overlaps it with
# nothing but their feet outside.
FLOOR = [(100, 300), (300, 300), (300, 400), (100, 400)]
AREA = {"id": "s1", "behaviorCode": "RESTRICTED_AREA", "behaviorVersion": "v1", "zoneId": "Kho",
        "zonePolygon": [list(point) for point in FLOOR]}


def standing(x, floor_y, ankles="both", confidence=0.9):
    """A person whose feet touch the floor at (x, floor_y)."""
    skeleton = [[0, 0]] * 17
    if ankles in ("both", "left"):
        skeleton[15] = [x - 10, floor_y]
    if ankles == "both":
        skeleton[16] = [x + 10, floor_y]
    return PoseDetection([x - 30, floor_y - 200, 60, 200], skeleton, confidence, "OTHER", False, None,
                         0.0, 180.0, (x, floor_y - 100))


@unittest.skipIf(MISSING, SKIP_REASON)
class RestrictedAreaTests(unittest.TestCase):
    def judge(self, person):
        return RULES["RESTRICTED_AREA"].judge(person, FLOOR)

    def test_feet_decide_not_the_body(self):
        self.assertTrue(self.judge(standing(200, 350)))
        leaning_over = standing(200, 450)  # hips at y=350 are inside, feet are not
        self.assertFalse(self.judge(leaning_over))
        self.assertTrue(RULES["PERSON_SITTING"].judge(
            PoseDetection([170, 250, 60, 200], [[0, 0]] * 17, .9, "SITTING", False, None, 0, 0, (200, 350)), FLOOR))

    def test_seen_ankles_win_over_the_box(self):
        # A long shadow or reflection stretches the box below the feet.
        person = standing(200, 350)
        person.bbox[3] += 100
        self.assertTrue(self.judge(person))

    def test_hidden_ankles_fall_back_to_the_bottom_of_the_box(self):
        self.assertTrue(self.judge(standing(200, 350, ankles="none")))
        self.assertFalse(self.judge(standing(200, 450, ankles="none")))
        self.assertTrue(self.judge(standing(200, 350, ankles="left")))

    def test_any_posture_counts(self):
        for posture in ("SITTING", "OTHER", "UNKNOWN"):
            person = standing(200, 350)
            person = PoseDetection(person.bbox, person.skeleton, .9, posture, False, None, 0, 0, person.anchor)
            self.assertIs(True, self.judge(person), posture)

    def play(self, scenario, person_at, seconds=60):
        """`person_at(second)` gives the people in view; returns events as (second, event)."""
        events, detector = [], mock.Mock()
        worker = StreamWorker("cam", {"rtspUrl": "x"}, detector, mock.Mock())
        image = np.zeros((500, 500, 3), np.uint8)
        with mock.patch.object(detection_pipeline, "publish_behavior", events.append):
            for index in range(seconds * 5):
                detector.infer.return_value = person_at(index / 5)
                worker._analyze(Frame(image, 1_800_000_000.0 + index / 5),
                                [scenario(index / 5) if callable(scenario) else scenario])
        return [(round(event.detectedAt.timestamp() - 1_800_000_000.0, 1), event) for event in events]

    def test_staying_three_seconds_is_one_alert(self):
        (second, event), = self.play(AREA, lambda _: [standing(200, 350)])
        self.assertEqual(3.0, second)
        self.assertEqual(("RESTRICTED_AREA", "OTHER", "Kho", 3.0, "ZONE_DWELL"),
                         (event.behaviorCode, event.posture, event.zoneId, event.metrics["dwellSec"],
                          event.metrics["template"]))
        self.assertNotIn("hipKneeAngleDeg", event.metrics)
        self.assertRegex(event.snapshotUrl, r"/area-[^/]+\.jpg$")

    def test_live_picture_marks_only_people_breaking_a_rule(self):
        worker = StreamWorker("cam", {"rtspUrl": "x"}, mock.Mock(), mock.Mock())
        inside, outside = standing(200, 350), standing(420, 350)
        with mock.patch("app.streaming.reader.annotate_preview", return_value=np.zeros((9, 9, 3), np.uint8)) as draw:
            worker._update_preview(np.zeros((500, 500, 3), np.uint8), [inside, outside], [AREA])
        self.assertEqual([True, False], draw.call_args.args[2])

    def test_walking_through_in_two_seconds_is_no_alert(self):
        self.assertEqual([], self.play(AREA, lambda t: [standing(200 if 10 <= t < 12 else 450, 350)]))

    def test_coming_back_later_is_a_new_alert(self):
        found = self.play(AREA, lambda t: [standing(200 if t < 10 or t >= 40 else 450, 350)])
        self.assertEqual([3.0, 43.0], [second for second, _ in found])

    def test_each_zone_has_its_own_seconds_and_changes_apply_while_running(self):
        self.assertEqual([20.0], [when for when, _ in self.play({**AREA, "dwellSeconds": 20},
                                                                lambda _: [standing(200, 350)])])
        self.assertEqual([10.0], [when for when, _ in self.play(
            lambda t: {**AREA, "dwellSeconds": 40 if t < 10 else 5}, lambda _: [standing(200, 350)])])

    def test_two_people_are_two_alerts_and_low_scores_are_none(self):
        self.assertEqual(2, len(self.play(AREA, lambda _: [standing(150, 350), standing(250, 380)])))
        self.assertEqual([], self.play(AREA, lambda _: [standing(200, 350, confidence=0.3)]))


@unittest.skipIf(MISSING, SKIP_REASON)
class ScenarioTests(unittest.TestCase):
    def test_known_behaviours_with_a_real_polygon_are_used(self):
        rows = [AREA, {**AREA, "behaviorCode": "PERSON_SITTING"}, {**AREA, "behaviorCode": "CLIMB_RAILING"},
                {**AREA, "zonePolygon": [[0, 0], [1, 1]]}]
        self.assertEqual(rows[:2], active_scenarios({"scenarios": rows}))

    def test_seconds_default_per_behaviour(self):
        self.assertEqual(3, confirm_seconds(AREA))
        self.assertEqual(3, confirm_seconds({**AREA, "dwellSeconds": None}))
        self.assertEqual(10, confirm_seconds({**AREA, "behaviorCode": "PERSON_SITTING"}))
        self.assertEqual(7, confirm_seconds({**AREA, "dwellSeconds": 7}))


if __name__ == "__main__":
    unittest.main()
