import unittest

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import cv2
    import numpy as np

    from app.streaming.scene import SceneWatch, detailed_share


def label(image):
    """The date and name most cameras print on the picture, also when covered."""
    cv2.putText(image, "2026-12-24 00:10:22", (20, 50), 0, 1.4, (255, 255, 255), 3)
    cv2.putText(image, "Camera 01", (980, 690), 0, 1.4, (255, 255, 255), 3)
    return image


def room():
    image = np.full((720, 1280, 3), 170, np.uint8)
    for x in range(0, 1280, 90):
        cv2.rectangle(image, (x, 100 + x % 400), (x + 60, 300 + x % 400), (90, 60, 40), -1)
        cv2.line(image, (x, 0), (1280 - x, 720), (40, 90, 120), 6)
    return label(image)


@unittest.skipIf(MISSING, SKIP_REASON)
class SceneTests(unittest.TestCase):
    def covered(self):
        noise = np.random.default_rng(1)
        return {
            "black": label(np.zeros((720, 1280, 3), np.uint8)),
            "dark with sensor noise": label(noise.integers(0, 14, (720, 1280, 3)).astype(np.uint8)),
            "hand on the lens": label(cv2.GaussianBlur(room(), (0, 0), 90)),
            "sheet of paper": label(np.full((720, 1280, 3), 200, np.uint8)),
        }

    def test_a_room_has_detail_and_a_covered_lens_has_not(self):
        self.assertGreater(detailed_share(room()), .6)
        for name, image in self.covered().items():
            self.assertLess(detailed_share(image), .25, name)

    def states(self, picture_at, seconds):
        watch, changes = SceneWatch(), []
        for index in range(seconds * 5):
            watch.update(picture_at(index / 5), 1_800_000_000 + index / 5)
            if watch.blind != (len(changes) % 2 == 1):
                changes.append(round(index / 5, 1))
        return changes

    def test_blind_after_ten_seconds_and_clear_again_after_two(self):
        clear, black = room(), self.covered()["black"]
        self.assertEqual([15.0, 32.0], self.states(lambda t: black if 5 <= t < 30 else clear, 40))

    def test_someone_walking_past_the_lens_is_not_a_covered_camera(self):
        clear, black = room(), self.covered()["black"]
        self.assertEqual([], self.states(lambda t: black if t % 12 < 8 else clear, 60))


if __name__ == "__main__":
    unittest.main()
