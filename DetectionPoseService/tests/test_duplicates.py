import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.duplicates import one_box_per_person  # noqa: E402


# Joints of someone sitting 460 px tall, in COCO order.
SEATED = [[90, 20], [100, 10], [80, 10], [110, 20], [70, 20], [130, 90], [50, 90], [150, 170], [30, 170],
          [120, 210], [60, 210], [115, 230], [65, 230], [170, 270], [20, 270], [170, 420], [20, 420]]


def person(dx=0, dy=0, height=460, score=0.6, hidden=()):
    joints = [[0, 0] if i in hidden else [x + dx + 500, y + dy + 300] for i, (x, y) in enumerate(SEATED)]
    return joints, height, score


class DuplicateBoxTests(unittest.TestCase):
    def test_short_and_tall_box_of_one_person_become_the_surer_one(self):
        # As recorded: same head and torso, the shorter box stops above the feet.
        tall, short = person(score=0.48), person(dx=6, dy=4, height=410, score=0.52, hidden=(15, 16))
        self.assertEqual([1], one_box_per_person([tall, short]))
        self.assertEqual([0], one_box_per_person([short, tall]))

    def test_two_people_side_by_side_are_both_kept(self):
        # Shoulder to shoulder: 0.5 m apart, with a seated person about 1.3 m tall.
        self.assertEqual([0, 1], one_box_per_person([person(), person(dx=177)]))

    def test_someone_close_behind_is_kept(self):
        self.assertEqual([0, 1], one_box_per_person([person(), person(dx=40, dy=-100)]))

    def test_order_of_the_others_does_not_change(self):
        boxes = [person(score=0.5), person(dx=600, score=0.9), person(dx=3, score=0.4), person(dx=1200, score=0.7)]
        self.assertEqual([0, 1, 3], one_box_per_person(boxes))

    def test_too_few_shared_joints_is_not_proof(self):
        only_face = person(hidden=range(4, 17))
        self.assertEqual([0, 1], one_box_per_person([person(), only_face]))

    def test_hidden_joints_are_not_compared(self):
        # Hidden joints are stored as [0, 0]; two of them must not look like a match.
        left, right = person(hidden=range(5, 17)), person(dx=900, hidden=range(5, 17))
        self.assertEqual([0, 1], one_box_per_person([left, right]))

    def test_nothing_seen(self):
        self.assertEqual([], one_box_per_person([]))


if __name__ == "__main__":
    unittest.main()
