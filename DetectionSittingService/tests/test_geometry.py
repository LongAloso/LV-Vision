import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.posture import posture_metrics  # noqa: E402
from app.domain.zone import point_in_polygon, valid_polygon  # noqa: E402


def side(shoulder, hip, knee, ankle=None):
    """Joints of the left side only, in image pixels (y grows downwards)."""
    joints = [None] * 17
    joints[5], joints[11], joints[13], joints[15] = shoulder, hip, knee, ankle
    return joints


class GeometryTests(unittest.TestCase):
    def test_boundary_is_inside_polygon(self):
        zone = [(0, 0), (100, 0), (100, 100), (0, 100)]
        self.assertTrue(valid_polygon(zone))
        self.assertTrue(point_in_polygon((0, 50), zone))
        self.assertTrue(point_in_polygon((50, 50), zone))
        self.assertFalse(point_in_polygon((101, 50), zone))

    def test_degenerate_polygon_rejected(self):
        self.assertFalse(valid_polygon([(0, 0), (1, 1), (2, 2)]))

    def test_seated_hip_and_knee(self):
        joints = [None] * 17
        joints[5], joints[11], joints[13], joints[15] = (0, 0), (0, 1), (1, 1), (1, 2)
        posture, torso, hip = posture_metrics(joints)
        self.assertEqual("SITTING", posture)
        self.assertAlmostEqual(90, torso)
        self.assertAlmostEqual(90, hip)

    def test_standing_does_not_match(self):
        joints = [None] * 17
        joints[5], joints[11], joints[13], joints[15] = (0, 0), (0, 1), (0, 2), (0, 3)
        self.assertEqual("OTHER", posture_metrics(joints)[0])

    def test_missing_joints_are_unknown_not_other(self):
        self.assertEqual("UNKNOWN", posture_metrics([None] * 17)[0])

    def test_hidden_ankles_still_show_sitting(self):
        self.assertEqual("SITTING", posture_metrics(side((0, 0), (0, 100), (80, 110)))[0])

    def test_hidden_knees_are_unknown(self):
        self.assertEqual("UNKNOWN", posture_metrics(side((0, 0), (0, 100), None, (90, 200)))[0])

    def test_leaning_back_on_a_chair_is_sitting(self):
        posture, _, hip = posture_metrics(side((-50, 0), (0, 87), (80, 112), (90, 200)))
        self.assertEqual("SITTING", posture)
        self.assertAlmostEqual(137, hip, delta=1)

    def test_facing_the_camera_is_sitting(self):
        self.assertEqual("SITTING", posture_metrics(side((0, 0), (0, 100), (5, 130), (5, 210)))[0])

    def test_standing_seen_from_a_high_camera_is_not_sitting(self):
        self.assertEqual("OTHER", posture_metrics(side((0, 0), (0, 100), (0, 160), (0, 225)))[0])

    def test_picking_something_up_with_bent_knees_is_not_sitting(self):
        self.assertEqual("OTHER", posture_metrics(side((90, 110), (0, 100), (20, 190), (-30, 265)))[0])

    def test_lying_down_is_not_sitting(self):
        self.assertEqual("OTHER", posture_metrics(side((100, 0), (0, 0), (-50, 20), (-80, 40)))[0])

    def test_one_bent_leg_is_enough_when_legs_are_crossed(self):
        joints = side((0, 0), (0, 100), (10, 180), (10, 260))
        joints[6], joints[12], joints[14] = (20, 0), (20, 100), (90, 115)
        self.assertEqual("SITTING", posture_metrics(joints)[0])

    def test_joints_on_one_spot_are_unknown(self):
        self.assertEqual("UNKNOWN", posture_metrics(side((5, 5), (5, 5), (5, 5), (5, 5)))[0])


if __name__ == "__main__":
    unittest.main()
