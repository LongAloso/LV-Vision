import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.posture import is_lying  # noqa: E402


def body(shoulder, hip, knee=None, ankle=None):
    """Joints of the left side only, in image pixels (y grows downwards)."""
    joints = [None] * 17
    joints[5], joints[11], joints[13], joints[15] = shoulder, hip, knee, ankle
    return joints


class LyingTests(unittest.TestCase):
    def test_flat_on_the_floor(self):
        self.assertIs(True, is_lying(body((0, 0), (100, 10), (180, 15), (260, 20)), 330, 80))
        self.assertIs(True, is_lying(body((260, 0), (160, 10), (80, 15), (0, 20)), 330, 80))

    def test_head_lower_than_hips_is_still_lying(self):
        self.assertIs(True, is_lying(body((0, 60), (90, 0), (170, 10), (240, 30)), 320, 120))

    def test_bending_over_is_not_lying(self):
        # Torso level but standing on both legs, arms reaching forward.
        self.assertIs(False, is_lying(body((0, 0), (100, 0), (105, 90), (100, 180)), 200, 190))

    def test_standing_and_sitting_are_not_lying(self):
        self.assertIs(False, is_lying(body((0, 0), (0, 100), (0, 190), (0, 280)), 90, 350))
        self.assertIs(False, is_lying(body((0, 0), (0, 100), (90, 110), (95, 200)), 180, 300))

    def test_arms_spread_wide_while_standing_is_not_lying(self):
        self.assertIs(False, is_lying(body((0, 0), (0, 100), None, None), 300, 200))

    def test_hidden_torso_is_judged_by_a_clearly_wide_box_only(self):
        self.assertIs(True, is_lying([None] * 17, 300, 100))
        self.assertIsNone(is_lying([None] * 17, 110, 100))
        self.assertIsNone(is_lying([None] * 17, 60, 200))

    def test_joints_on_one_spot_are_not_a_torso(self):
        self.assertIsNone(is_lying(body((5, 5), (5, 5)), 60, 200))


if __name__ == "__main__":
    unittest.main()
