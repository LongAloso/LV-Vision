import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.tracker import PersonTracker  # noqa: E402


def standing(center_x: float, score: float = 0.9, y: float = 100) -> tuple[list[float], float]:
    """A 1.7 m tall, 0.5 m wide person at 100 pixels per metre; box is x, y, width, height."""
    return [center_x - 25, y, 50, 170], score


class TrackerTests(unittest.TestCase):
    def test_still_person_keeps_one_id(self):
        tracker = PersonTracker()
        ids = {tracker.update([standing(200 + (i % 3))], i / 5)[0] for i in range(50)}
        self.assertEqual({1}, ids)

    def test_walking_person_at_five_fps_keeps_id(self):
        # 1.4 m/s = 28 px between frames: neighbouring boxes overlap by only 0.28.
        tracker = PersonTracker()
        ids = {tracker.update([standing(100 + 28 * i)], i / 5)[0] for i in range(40)}
        self.assertEqual({1}, ids)

    def test_running_person_without_any_overlap_keeps_id(self):
        # 3 m/s at 5 fps = 60 px, more than the 50 px box width.
        tracker = PersonTracker()
        ids = {tracker.update([standing(100 + 60 * i)], i / 5)[0] for i in range(20)}
        self.assertEqual({1}, ids)

    def test_falling_person_keeps_id_even_when_a_frame_is_missed(self):
        tracker = PersonTracker()
        tracker.update([([200, 100, 50, 170], 0.9)], 0)
        # 0.4 s later flat on the same floor: a third of the height, three times the width.
        self.assertEqual([1], tracker.update([([190, 215, 170, 55], 0.3)], 0.4))
        for i in range(3, 15):
            self.assertEqual([1], tracker.update([([190, 215, 170, 55], 0.3)], i / 5))
        self.assertEqual([1], tracker.update([([200, 100, 50, 170], 0.9)], 3.0))

    def test_a_clearer_box_takes_over_from_a_faint_part_of_the_same_person(self):
        tracker = PersonTracker()
        tracker.update([([100, 420, 300, 140], 0.9)], 0)
        # The model now sees the whole body well, and still a faint half of it.
        self.assertEqual([None, 1], tracker.update([([100, 420, 300, 140], 0.2), ([90, 395, 690, 180], 0.7)], 0.2))
        self.assertEqual([1], tracker.update([([90, 395, 690, 180], 0.7)], 0.4))

    def test_someone_clear_beside_a_faint_person_is_someone_else(self):
        tracker = PersonTracker()
        tracker.update([standing(200)], 0)
        self.assertEqual([1, 2], tracker.update([standing(200, 0.2), standing(300)], 0.2))

    def test_someone_much_smaller_in_the_background_is_someone_else(self):
        tracker = PersonTracker()
        tracker.update([([200, 100, 50, 170], 0.9)], 0)
        self.assertEqual([2], tracker.update([([210, 110, 20, 70], 0.9)], 0.2))

    def test_two_people_crossing_with_occlusion_keep_their_ids(self):
        tracker = PersonTracker()
        left_id = right_id = None
        for i in range(41):
            left, right = 100 + 20 * i, 900 - 20 * i
            if abs(left - right) < 40:  # one body hides the other
                tracker.update([standing(left)], i / 5)
                continue
            found = tracker.update([standing(left), standing(right)], i / 5)
            if i == 0:
                left_id, right_id = found
        self.assertNotEqual(left_id, right_id)
        self.assertEqual([left_id, right_id], found)

    def test_result_order_follows_detection_order(self):
        tracker = PersonTracker()
        first = tracker.update([standing(100), standing(600)], 0)
        self.assertEqual(first[::-1], tracker.update([standing(600), standing(100)], 0.2))

    def test_low_score_keeps_a_track_but_never_starts_one(self):
        tracker = PersonTracker()
        self.assertEqual([None, None], tracker.update([standing(200, 0.2), standing(500, 0.45)], 0))
        known = tracker.update([standing(200, 0.9)], 0.2)
        self.assertEqual([1], known)
        self.assertEqual([1], tracker.update([standing(200, 0.2)], 0.4))

    def test_strong_box_wins_over_weak_duplicate(self):
        tracker = PersonTracker()
        tracker.update([standing(200)], 0)
        self.assertEqual([None, 1], tracker.update([standing(200, 0.2), standing(206, 0.9)], 0.2))

    def test_short_gap_keeps_id_and_long_gap_does_not(self):
        tracker = PersonTracker()
        tracker.update([standing(200)], 0)
        self.assertEqual([1], tracker.update([standing(200)], 2.9))
        self.assertEqual([2], tracker.update([standing(200)], 6.0))

    def test_person_far_away_is_someone_else(self):
        tracker = PersonTracker()
        tracker.update([standing(100)], 0)
        self.assertEqual([2], tracker.update([standing(900)], 0.2))

    def test_trackers_do_not_share_ids(self):
        # The reason Ultralytics' tracker was not used: a second camera reset the first one's counter.
        one = PersonTracker()
        one.update([standing(100)], 0)
        two = PersonTracker()
        two.update([standing(100)], 0)
        self.assertEqual([1, 2], one.update([standing(100), standing(600)], 0.2))

    def test_empty_frame_and_zero_size_box(self):
        tracker = PersonTracker()
        self.assertEqual([], tracker.update([], 0))
        self.assertEqual([None], tracker.update([([10, 10, 0, 0], 0.9)], 0.2))


if __name__ == "__main__":
    unittest.main()
