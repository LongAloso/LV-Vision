import unittest
from datetime import datetime, timedelta, timezone

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import numpy as np

    from app.application.scenario_runtime import active_scenarios, confirm_seconds, on_duty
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

    def test_zone_keeps_its_place_when_the_camera_changes_resolution(self):
        # Drawn on a 1000 x 250 picture, while the frames here are 500 x 500.
        drawn = {**AREA, "frameWidth": 1000, "frameHeight": 250,
                 "zonePolygon": [[200, 150], [600, 150], [600, 200], [200, 200]]}
        self.assertEqual([3.0], [when for when, _ in self.play(drawn, lambda _: [standing(200, 350)])])
        self.assertEqual([], self.play(drawn, lambda _: [standing(420, 350)]))
        worker = StreamWorker("cam", {"rtspUrl": "x"}, mock.Mock(), mock.Mock())
        with mock.patch("app.streaming.reader.annotate_preview", return_value=np.zeros((9, 9, 3), np.uint8)) as draw:
            worker._update_preview(np.zeros((500, 500, 3), np.uint8), [standing(200, 350)], [drawn])
        self.assertEqual(([True], [FLOOR]), draw.call_args.args[2:])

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

    def test_a_thing_that_never_moves_is_no_alert(self):
        # Seen on a real camera at night: a thing in the room, scored 0.41 to 0.60 for hours.
        self.assertEqual([], self.play(AREA, lambda _: [standing(200, 350, confidence=0.6)]))

    def test_a_trembling_box_is_not_movement(self):
        def thing(t):
            index = round(t * 5)
            seen = standing(200 + index % 3 * 5, 350, confidence=0.6)
            if index % 10 == 9:  # now and then only the lower half is found
                seen.bbox[1], seen.bbox[3] = 250, 100
            return [seen]
        self.assertEqual([], self.play(AREA, thing))

    def test_someone_hard_to_see_who_walked_in_is_an_alert(self):
        def intruder(t):  # stops in the zone after four seconds
            return [standing(round(450 - min(t, 4) * 62.5), 350, confidence=0.55 if t < 1 else 0.45)]
        (second, _), = self.play(AREA, intruder)
        self.assertLess(second, 7)

    def test_someone_hard_to_see_who_starts_moving_is_an_alert(self):
        found = self.play(AREA, lambda t: [standing(round(150 + max(0, min(t - 20, 2)) * 50), 350, confidence=0.6)])
        self.assertEqual(1, len(found))
        self.assertTrue(20 < found[0][0] < 26, found[0][0])


@unittest.skipIf(MISSING, SKIP_REASON)
class ScenarioTests(unittest.TestCase):
    def test_known_behaviours_with_a_real_polygon_are_used(self):
        rows = [AREA, {**AREA, "behaviorCode": "PERSON_SITTING"}, {**AREA, "behaviorCode": "CLIMB_RAILING"},
                {**AREA, "zonePolygon": [[0, 0], [1, 1]]}]
        self.assertEqual(rows[:2], active_scenarios({"scenarios": rows}))

    def at(self, day, clock, schedule):
        """`day` of December 2026 in Vietnam; the 21st is a Monday."""
        hour, minute = map(int, clock.split(":"))
        moment = datetime(2026, 12, day, hour, minute, tzinfo=timezone(timedelta(hours=7)))
        return on_duty({**AREA, "schedule": schedule}, moment.timestamp())

    def test_no_schedule_means_always(self):
        self.assertTrue(self.at(21, "03:00", None))
        self.assertTrue(on_duty(AREA, 0))

    def test_hours_within_one_day(self):
        office = {"days": [1, 2, 3, 4, 5], "start": "08:00", "end": "17:30"}
        self.assertEqual([False, True, True, False], [self.at(21, clock, office) for clock in
                                                      ("07:59", "08:00", "17:29", "17:30")])
        self.assertFalse(self.at(26, "10:00", office))  # Saturday

    def test_a_night_belongs_to_the_day_it_starts(self):
        friday_night = {"days": [5], "start": "22:00", "end": "06:00"}
        self.assertEqual([False, True, True, False, False], [self.at(day, clock, friday_night) for day, clock in (
            (25, "05:00"), (25, "22:00"), (26, "05:59"), (26, "06:00"), (26, "23:00"))])
        sunday_night = {"days": [7], "start": "22:00", "end": "06:00"}
        self.assertTrue(self.at(21, "05:00", sunday_night))

    def test_same_start_and_end_is_a_whole_day(self):
        weekend = {"days": [6, 7], "start": "00:00", "end": "00:00"}
        self.assertEqual([False, True, True, False], [self.at(day, clock, weekend) for day, clock in (
            (25, "23:59"), (26, "00:00"), (27, "23:59"), (28, "00:00"))])

    def test_seconds_default_per_behaviour(self):
        self.assertEqual(3, confirm_seconds(AREA))
        self.assertEqual(3, confirm_seconds({**AREA, "dwellSeconds": None}))
        self.assertEqual(10, confirm_seconds({**AREA, "behaviorCode": "PERSON_SITTING"}))
        self.assertEqual(7, confirm_seconds({**AREA, "dwellSeconds": 7}))


if __name__ == "__main__":
    unittest.main()
