import functools
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import cv2
    import numpy as np

    from app.streaming import view
    from app.streaming.view import ViewWatch

START = 1_800_000_000.0


@functools.cache
def wide_room():
    """Larger than the picture, so that turning the camera shows more of the room and no black border."""
    noise = np.random.default_rng(4)
    image = np.full((1000, 1700, 3), 170, np.uint8)
    for _ in range(70):
        x, y, width, height = (int(value) for value in noise.integers((0, 0, 40, 40), (1650, 950, 260, 260)))
        cv2.rectangle(image, (x, y), (x + width, y + height), [int(value) for value in noise.integers(20, 235, 3)], -1)
    return image


@functools.cache
def look(dx=0, dy=0, turn=0.0):
    matrix = cv2.getRotationMatrix2D((850, 500), turn, 1)
    matrix[:, 2] -= (210 + dx, 140 + dy)
    return cv2.warpAffine(wide_room(), matrix, (1280, 720))


def infrared(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32) * .5
    gray += np.random.default_rng(2).normal(0, 6, gray.shape)
    return cv2.cvtColor(np.clip(gray, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def with_person(image, x):
    image = image.copy()
    cv2.rectangle(image, (x, 150), (x + 230, 719), (60, 70, 160), -1)
    return image


@unittest.skipIf(MISSING, SKIP_REASON)
class ViewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "views" / "cam-1.npy"
        self.clock = START

    def play(self, watch, picture, seconds):
        """Returns the seconds after which `moved` changed."""
        changes, before = [], watch.moved
        for index in range(seconds):
            watch.update(picture(index) if callable(picture) else picture, self.clock)
            self.clock += 1
            if watch.moved != before:
                before = watch.moved
                changes.append(index)
        return changes

    def learned(self):
        watch = ViewWatch(self.file)
        self.play(watch, look(), 60)
        self.assertTrue(self.file.exists())
        return watch

    def test_a_shifted_camera_is_told_after_half_a_minute_and_withdrawn_when_put_back(self):
        watch = self.learned()
        self.assertEqual([30], self.play(watch, look(dx=64), 60))
        self.assertTrue(watch.moved)
        self.assertEqual([10], self.play(watch, look(), 30))

    def test_every_way_of_moving_is_noticed(self):
        for name, picture in {"right": look(dx=50), "up": look(dy=-40), "elsewhere": look(dx=200, dy=130),
                              "tilted": look(turn=12)}.items():
            with self.subTest(name):
                self.assertEqual([30], self.play(self.learned(), picture, 60))
                self.file.unlink()

    def test_light_infrared_and_people_are_not_a_move(self):
        watch = self.learned()
        for name, picture in {"dim": (look() * .4).astype(np.uint8), "infrared": infrared(look()),
                              "someone walks about": lambda second: with_person(look(), second * 9 % 1000),
                              "someone stays": with_person(look(), 500)}.items():
            with self.subTest(name):
                self.assertEqual([], self.play(watch, picture, 90))

    def test_a_dark_or_covered_picture_says_nothing_either_way(self):
        noise = np.random.default_rng(3)
        nearly_dark = look() // 40 + noise.integers(0, 9, (720, 1280, 3)).astype(np.uint8)
        nearly_dark[300:, 700:] = look()[300:, 700:] // 3  # a lamp in one corner
        for picture in (np.zeros((720, 1280, 3), np.uint8), nearly_dark):
            watch = self.learned()
            self.assertEqual([], self.play(watch, picture, 90))
            self.play(watch, look(dx=64), 40)
            self.assertTrue(watch.moved)
            self.assertEqual([], self.play(watch, picture, 90))
            self.assertTrue(watch.moved)
            self.file.unlink()

    def test_the_verdict_on_real_measurements(self):
        for in_place, shifted, detail, verdict in (
                (.44, .30, 1.0, False),  # the least alike pair of one real view, evening and infrared
                (.07, .55, 1.0, True), (.40, .55, 1.0, True),  # knocked; a room full of long straight edges
                (.10, .15, 1.0, True), (.10, .15, .5, None)):  # turned to another wall; almost dark
            with mock.patch.object(view, "compare", return_value=(in_place, shifted)):
                self.assertIs(verdict, view.looks_moved(None, None, detail), (in_place, shifted, detail))

    def test_short_shaking_is_not_a_move(self):
        watch = self.learned()
        self.assertEqual([], self.play(watch, lambda second: look(dx=80) if second % 40 < 25 else look(), 160))

    def test_the_view_survives_a_restart_because_cameras_move_while_unplugged(self):
        self.learned()
        self.assertEqual([30], self.play(ViewWatch(self.file), look(dx=64), 60))

    def test_a_break_in_the_video_does_not_count_as_waiting(self):
        watch = self.learned()
        self.play(watch, look(dx=64), 20)
        watch.pause()
        self.clock += 600
        self.assertEqual([30], self.play(watch, look(dx=64), 60))

    def test_accepting_makes_the_new_view_the_right_one(self):
        watch = self.learned()
        self.play(watch, look(dx=64), 60)
        watch.accept()
        self.assertFalse(watch.moved)
        self.assertFalse(self.file.exists())
        self.assertEqual([], self.play(watch, look(dx=64), 120))
        self.assertEqual([30], self.play(watch, look(), 60))

    def test_a_camera_still_being_aimed_is_not_learned_half_way(self):
        watch = ViewWatch(self.file)
        self.play(watch, lambda second: look(dx=100 if second < 30 else 0), 60)
        self.assertFalse(self.file.exists())
        self.play(watch, look(), 60)
        self.assertTrue(self.file.exists())
        self.assertEqual([], self.play(watch, look(), 60))

    def test_a_damaged_file_is_learned_again(self):
        self.file.parent.mkdir(parents=True)
        for content in (b"", b"not numpy", b"\x93NUMPY\x01\x00"):
            self.file.write_bytes(content)
            with self.assertLogs("app.streaming.view", "ERROR"):
                watch = ViewWatch(self.file)
            self.play(watch, look(), 60)
            self.assertEqual([30], self.play(watch, look(dx=64), 60))

    def test_a_disk_problem_does_not_stop_the_camera(self):
        self.file.parent.write_text("a file where the folder should be")
        with self.assertLogs("app.streaming.view", "ERROR"):
            watch = ViewWatch(self.file)
            self.play(watch, look(), 60)
        self.assertEqual([30], self.play(watch, look(dx=64), 60))


if __name__ == "__main__":
    unittest.main()
