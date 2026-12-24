import unittest

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import numpy as np

    from app.application import detection_pipeline
    from app.application.scenario_runtime import confirm_seconds
    from app.inference.detector import PoseDetection
    from app.streaming.latest_frame import Frame
    from app.streaming.reader import StreamWorker
    from unittest import mock

FLOOR = [[0, 0], [500, 0], [500, 500], [0, 500]]
FALL = {"id": "f", "behaviorCode": "FALL", "behaviorVersion": "v1", "zoneId": "San", "zonePolygon": FLOOR}
STILL = {**FALL, "id": "l", "behaviorCode": "LYING_MOTIONLESS"}
# A 1.7 m person at 100 px per metre, torso 50 px, on a floor at y=400.
SHOULDER_UP, SHOULDER_CHAIR, SHOULDER_GROUND = 260, 310, 345


def person(posture, shoulder_y, x=200, confidence=0.9, shift=0):
    """Only shoulders and hips are seen; `shift` moves the whole body sideways."""
    x += shift
    skeleton = [[0, 0]] * 17
    if posture == "LYING":
        skeleton[5], skeleton[6], skeleton[11], skeleton[12] = [x, 385], [x, 395], [x + 50, 385], [x + 50, 395]
        box, anchor = [x - 30, 370, 170, 40], (x + 50, 390)
    else:
        skeleton[5], skeleton[6] = [x - 15, shoulder_y], [x + 15, shoulder_y]
        skeleton[11], skeleton[12] = [x - 10, shoulder_y + 50], [x + 10, shoulder_y + 50]
        box, anchor = [x - 25, shoulder_y - 30, 50, 430 - shoulder_y], (x, shoulder_y + 50)
    return PoseDetection(box, skeleton, confidence, posture, False, None, 0.0, 180.0, anchor)


def standing(**kwargs): return person("OTHER", SHOULDER_UP, **kwargs)
def on_chair(**kwargs): return person("SITTING", SHOULDER_CHAIR, **kwargs)
def on_ground(**kwargs): return person("SITTING", SHOULDER_GROUND, **kwargs)
def lying(**kwargs): return person("LYING", 390, **kwargs)


def falling(t, at=10, before=standing, **kwargs):
    """Goes down in 0.6 s, flat on the floor from `at` + 0.6."""
    if t < at:
        return before()
    return person("OTHER", 330) if t < at + 0.59 else lying(**kwargs)


@unittest.skipIf(MISSING, SKIP_REASON)
class FallTests(unittest.TestCase):
    def play(self, scenario, person_at, seconds=30, close_up=lambda t, clockwise: None):
        """`person_at(second)` gives who is in view: one person, a list or None; returns when each alert was sent."""
        events, detector = [], mock.Mock()
        self.looks = []
        worker = StreamWorker("cam", {"rtspUrl": "x"}, detector, mock.Mock())
        with mock.patch.object(detection_pipeline, "publish_behavior", events.append):
            for index in range(seconds * 5):
                found = person_at(index / 5)
                detector.infer.return_value = found if isinstance(found, list) else [found] if found else []
                detector.find_lying.side_effect = lambda _image, _box, clockwise, t=index / 5: (
                    self.looks.append(t), close_up(t, clockwise))[1]
                worker._analyze(Frame(np.zeros((500, 500, 3), np.uint8), 1_800_000_000.0 + index / 5), [scenario])
        self.events = events
        return [round(event.detectedAt.timestamp() - 1_800_000_000.0, 1) for event in events]

    def test_fall_from_standing_is_one_alert_after_three_seconds(self):
        self.assertEqual([13.6], self.play(FALL, falling))
        event, = self.events
        self.assertEqual(("FALL", "LYING", "San", "POSTURE_CHANGE"),
                         (event.behaviorCode, event.posture, event.zoneId, event.metrics["template"]))
        self.assertRegex(event.snapshotUrl, r"/fall-[^/]+\.jpg$")

    def test_fall_from_a_chair_counts(self):
        self.assertEqual([13.6], self.play(FALL, lambda t: falling(t, before=on_chair)))

    def test_getting_up_at_once_is_no_alert(self):
        self.assertEqual([], self.play(FALL, lambda t: falling(t) if t < 12.4 else standing()))

    def test_lying_down_slowly_is_no_fall(self):
        # Standing, then sitting on the floor for a few seconds, then lying down.
        self.assertEqual([], self.play(
            FALL, lambda t: standing() if t < 10 else on_ground() if t < 14 else lying()))

    def test_an_earlier_fall_is_forgotten_after_getting_up(self):
        def person_at(t):
            if t < 12.4:
                return falling(t)
            return person("OTHER", 330) if t < 13 else standing() if t < 18 else on_ground() if t < 24 else lying()
        self.assertEqual([], self.play(FALL, person_at, seconds=40))

    def test_someone_already_lying_when_first_seen_is_no_fall(self):
        self.assertEqual([], self.play(FALL, lambda _: lying()))

    def test_a_faint_picture_of_a_known_person_still_counts(self):
        self.assertEqual([13.6], self.play(FALL, lambda t: falling(t, confidence=.25)))
        self.assertEqual([], self.play(FALL, lambda t: falling(t, confidence=.18)))

    def test_a_picture_too_faint_to_judge_after_the_fall_still_counts(self):
        self.assertEqual([13.6], self.play(FALL, lambda t: falling(t, confidence=.9 if t < 11.4 else .17)))
        self.assertEqual(.9, self.events[0].confidence)  # reported with the last clear picture

    def test_a_helper_does_not_take_over_the_fall(self):
        # Someone stands in front for a moment; the person on the floor is then seen again.
        self.assertEqual([13.6], self.play(FALL, lambda t: person("OTHER", 240, x=300) if 11.4 <= t < 11.8 else falling(t)))

    def test_a_new_number_on_the_floor_is_the_person_who_fell(self):
        # The box shrinks to the head and shoulders, then jumps back to the whole body.
        def person_at(t):
            found = falling(t)
            box = [170, 370, 85, 40] if 11 <= t < 11.4 else [170, 370, 42, 36] if 11.4 <= t < 11.8 else found.bbox
            return PoseDetection(box, found.skeleton, .9, found.posture, False, None, 0, 180, found.anchor)
        # Counting starts over with the new number, so this comes a second late.
        self.assertEqual([14.8], self.play(FALL, person_at))

    def test_two_boxes_for_the_person_who_fell_do_not_lose_the_fall(self):
        # Seen on a public clip: for a moment the model draws the legs and the upper body apart.
        def part(posture, x, y, width, height):
            return PoseDetection([x, y, width, height], [[0, 0]] * 17, .9, posture, False, None, 0, 180,
                                 (x + width / 2, y + height / 2))

        def person_at(t):
            if 11 <= t < 11.2:
                return [part("LYING", 170, 370, 50, 40), part("OTHER", 260, 370, 50, 48)]
            return part("LYING", 255, 370, 72, 48) if 11.2 <= t < 11.4 else falling(t)
        self.assertEqual(1, len(self.play(FALL, person_at)))

    def test_someone_else_lying_elsewhere_did_not_fall(self):
        self.assertEqual([13.6], self.play(FALL, lambda t: falling(t) if t < 11.4 else lying(x=20) if t < 12 else
                                           person("LYING", 390, x=400)))

    def test_losing_sight_of_someone_who_fell_still_alerts(self):
        self.assertEqual([13.6], self.play(FALL, lambda t: falling(t) if t < 11.4 else None))
        self.assertEqual("LYING", self.events[0].posture)

    def sinking(self, t, after=None):
        """Comes down fast and is last seen folded up, before anyone could call it lying."""
        return standing() if t < 10 else person("OTHER", 330) if t < 10.6 else after

    def test_someone_who_came_down_fast_and_vanished_is_searched_for(self):
        # Found with one of the two turns only: at 10.6 and 11.0.
        self.assertEqual([14.0], self.play(FALL, self.sinking, close_up=lambda t, clockwise:
                                           None if clockwise else lying(confidence=.6)))
        self.assertEqual("LYING", self.events[0].posture)
        self.assertEqual([10.6, 10.8, 11.0], self.looks)

    def test_found_on_the_floor_and_then_seen_again_is_one_alert(self):
        self.assertEqual([14.0], self.play(FALL, lambda t: self.sinking(t, lying() if t > 13 else None),
                                           close_up=lambda t, clockwise: None if clockwise else lying()))

    def test_one_close_up_is_not_enough(self):
        self.assertEqual([], self.play(FALL, self.sinking, close_up=lambda t, _: lying() if t < 10.7 else None))
        self.assertEqual((10.6, 13.4), (self.looks[0], self.looks[-1]))  # then the search is given up

    def test_only_people_who_came_down_fast_are_searched_for(self):
        for person_at in (lambda t: standing() if t < 10 else None,  # walked out of view
                          lambda t: self.sinking(t, on_ground()),  # sat down and stayed in view
                          lambda t: self.sinking(t, person("OTHER", 215, x=230))):  # stands there again, new number
            self.assertEqual([], self.play(FALL, person_at, close_up=lambda *_: lying()))
            self.assertEqual([], self.looks)

    def test_no_search_without_a_fall_zone(self):
        self.play(STILL, self.sinking, close_up=lambda *_: lying())
        self.assertEqual([], self.looks)

    def test_losing_sight_of_someone_standing_or_getting_up_is_no_alert(self):
        self.assertEqual([], self.play(FALL, lambda t: standing() if t < 10 else None))
        self.assertEqual([], self.play(FALL, lambda t: falling(t) if t < 11.4 else
                                       person("OTHER", 330) if t < 12 else standing() if t < 13.2 else None))

    def test_someone_standing_where_the_fallen_person_was_lost_is_no_alert(self):
        # Got up unseen and came back into view under a new number.
        self.assertEqual([], self.play(FALL, lambda t: falling(t) if t < 11.4 else None if t < 12 else
                                       person("OTHER", 240, x=250)))

    def test_on_the_back_with_feet_to_the_camera_counts(self):
        # Looks seated, but only 60 px high instead of the 170 px of someone standing.
        def low(t):
            found = falling(t)
            if t < 10.59:
                return found
            seated = person("SITTING", 380)
            return PoseDetection([175, 350, 90, 60], seated.skeleton, .9, "SITTING", False, None, 0, 0, (200, 400))
        self.assertEqual([13.6], self.play(FALL, low))

    def folded(self, height, width=130, shoulder_y=380):
        """Seen from the front with the head on the floor: neither flat nor seated, just low and wide."""
        found = person("OTHER", shoulder_y)
        return PoseDetection([200 - width // 2, 410 - height, width, height], found.skeleton, .9, "OTHER",
                             False, None, 0, 180, (200, 400))

    def test_collapsing_towards_the_camera_counts(self):
        for before in (standing, on_chair):
            self.assertEqual([13.6], self.play(FALL, lambda t: before() if t < 9 else standing() if t < 10 else
                                               person("OTHER", 330) if t < 10.59 else self.folded(94)))

    def test_push_ups_are_no_fall(self):
        # Down and up once every 1.6 s: someone who fell does not rise again and again.
        def person_at(t):
            if t < 10.6:
                return standing() if t < 10 else person("OTHER", 330)
            return self.folded(64) if (t - 10.6) % 1.6 < .79 else self.folded(100)
        self.assertEqual([], self.play(FALL, person_at))

    def test_kneeling_or_crouching_quickly_is_no_fall(self):
        for shape in ((125, 130), (94, 80), (94, 130, 340)):  # still tall, not wider than high, shoulders up
            self.assertEqual([], self.play(FALL, lambda t: standing() if t < 10 else self.folded(*shape)))

    def test_getting_down_on_hands_and_knees_slowly_is_no_fall(self):
        self.assertEqual([], self.play(FALL, lambda t: standing() if t < 10 else person("OTHER", 330)
                                       if t < 13 else self.folded(94)))

    def test_sitting_down_on_the_floor_quickly_is_no_fall(self):
        self.assertEqual([], self.play(FALL, lambda t: standing() if t < 10 else
                                       person("OTHER", 330) if t < 10.4 else on_ground()))

    def test_falling_out_of_bed_counts(self):
        def raised(pixels):
            found = lying()
            x, y, width, height = found.bbox
            return PoseDetection([x, y - pixels, width, height],
                                 [[a, b - pixels] if a else [0, 0] for a, b in found.skeleton],
                                 .9, "LYING", False, None, 0.0, 180.0, (found.anchor[0], found.anchor[1] - pixels))

        def person_at(t):
            if t < 10.4:  # stands, then climbs into a bed 1 m high
                return standing() if t < 10 else person("OTHER", 250)
            return raised(100) if t < 30 else raised(50) if t < 30.4 else lying()
        self.assertEqual([33.4], self.play(FALL, person_at, seconds=50))

    def test_falling_outside_the_zone_is_no_alert(self):
        bed = {**FALL, "zonePolygon": [[300, 0], [500, 0], [500, 500], [300, 500]]}
        self.assertEqual([], self.play(bed, falling))

    def test_second_fall_is_a_new_alert(self):
        self.assertEqual([13.6, 43.6], self.play(
            FALL, lambda t: falling(t) if t < 20 else
            person("OTHER", 330) if t < 20.6 else falling(t, at=40), seconds=60))

    def test_motionless_for_thirty_seconds_is_one_alert(self):
        # The first second only shows that nothing moved, so counting starts after it.
        self.assertEqual([31.0], self.play(STILL, lambda _: lying(), seconds=60))
        self.assertRegex(self.events[0].snapshotUrl, r"/lying-[^/]+\.jpg$")

    def test_small_jitter_of_the_model_is_still_motionless(self):
        self.assertEqual([31.0], self.play(STILL, lambda t: lying(shift=round(t * 5) % 3 * 4), seconds=60))

    def test_moving_on_the_floor_is_not_motionless(self):
        self.assertEqual([], self.play(STILL, lambda t: lying(shift=round(t * 25)) if t < 8 else
                                       lying(shift=round(abs(t % 16 - 8) * 25)), seconds=60))

    def test_sitting_or_standing_still_is_not_lying_motionless(self):
        for still in (standing, on_chair, on_ground):
            self.assertEqual([], self.play(STILL, lambda _: still(), seconds=60))

    def test_seconds_default_per_behaviour(self):
        self.assertEqual((3, 30, 12), (confirm_seconds(FALL), confirm_seconds(STILL),
                                       confirm_seconds({**STILL, "dwellSeconds": 12})))


if __name__ == "__main__":
    unittest.main()
