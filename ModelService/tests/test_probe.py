"""What is accepted as a model and what it finds in a picture. Needs the packages in requirements.txt."""

import io
import os
import pickle
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("MODEL_DIR", tempfile.mkdtemp())

from PIL import Image

from app import files
from small_models import yolo

PHONE, SAME_PHONE = [32, 32, 20, 10, .9, .1], [33, 32, 20, 10, .8, .1]


def picture(width=640, height=320, kind="JPEG", **options) -> io.BytesIO:
    file = io.BytesIO()
    Image.new("RGB", (width, height), (90, 120, 40)).save(file, kind, **options)
    file.seek(0)
    return file


class ProbeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, value in (("FOLDER", Path(folder.name)), ("KEEP_FREE_BYTES", 0)):
            patcher = mock.patch.object(files, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def left(self):
        return sorted(path.name for path in files.FOLDER.iterdir())

    def test_a_model_is_kept_under_its_checksum(self):
        content = yolo([PHONE])
        sha256, size, facts = files.keep(io.BytesIO(content))
        self.assertEqual({"classes": ["phone", "book"], "width": 64, "height": 64}, facts)
        self.assertEqual((len(content), [f"{sha256}.onnx"]), (size, self.left()))
        self.assertTrue(files.is_intact(sha256))
        files.path_of(sha256).write_bytes(content[:-1])
        self.assertFalse(files.is_intact(sha256))
        self.assertFalse(files.is_intact("0" * 64))

    def test_anything_else_is_refused_and_leaves_nothing_behind(self):
        ran = files.FOLDER / "ran"

        class Harmful:
            def __reduce__(self):
                return os.mkdir, (str(ran),)

        for name, content in {
                "empty": b"", "text": b"hello", "cut short": yolo([PHONE])[:200], "pickle, as in .pt": pickle.dumps(Harmful()),
                "other task": yolo([PHONE], task="pose"), "names do not fit": yolo([PHONE], names="{0: 'phone'}"),
                "names are code": yolo([PHONE], names="__import__('os').mkdir('ran')"), "no names": yolo([PHONE], names="{}"),
                "not a number": yolo([[float("nan"), 32, 20, 10, .9, .1]]), "too small": yolo([PHONE], size=16)}.items():
            with self.subTest(name):
                with self.assertRaises(files.Refused) as refused:
                    files.keep(io.BytesIO(content))
                self.assertGreater(len(str(refused.exception)), 20)
                self.assertEqual([], self.left())

    def test_the_process_that_opens_the_file_does_not_get_our_passwords(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "secret", "JWT_KEY": "secret"}), \
                mock.patch.object(files.subprocess, "run", wraps=files.subprocess.run) as run:
            files.keep(io.BytesIO(yolo([PHONE])))
        self.assertNotIn("secret", str(run.call_args.kwargs["env"]))

    def test_a_full_disk_refuses_before_writing(self):
        with mock.patch.object(files, "KEEP_FREE_BYTES", 2 ** 60), self.assertRaisesRegex(files.Refused, "Ổ đĩa"):
            files.keep(io.BytesIO(yolo([PHONE])))
        self.assertEqual([], self.left())

    def test_a_model_that_never_finishes_is_stopped(self):
        with mock.patch.object(files, "PROBE_SECONDS", .01), self.assertRaisesRegex(files.Refused, "quá lâu"):
            files.keep(io.BytesIO(yolo([PHONE])))
        self.assertEqual([], self.left())

    def look(self, image, *boxes, confidence=.25):
        sha256, _, _ = files.keep(io.BytesIO(yolo(list(boxes))))
        return files.try_out(sha256, image, confidence)

    def test_boxes_are_in_points_of_the_original_picture(self):
        found = self.look(picture(640, 320), PHONE, SAME_PHONE)
        self.assertEqual((640, 320), (found["width"], found["height"]))
        self.assertEqual([{"name": "phone", "confidence": .9, "box": [220, 110, 420, 210]}], found["boxes"])
        self.assertEqual([110, 220, 210, 420], [box["box"] for box in self.look(
            picture(320, 640), [32, 32, 10, 20, .9, .1])["boxes"]][0])

    def test_unsure_boxes_and_boxes_beside_the_picture_are_left_out(self):
        edge = [6, 32, 20, 10, .1, .7]
        found = self.look(picture(640, 320), PHONE, [32, 5, 8, 8, .9, .1], edge)["boxes"]
        self.assertEqual([("phone", [220, 110, 420, 210]), ("book", [0, 110, 160, 210])],
                         [(box["name"], box["box"]) for box in found])
        self.assertEqual(["phone"], [box["name"] for box in self.look(picture(), PHONE, edge, confidence=.8)["boxes"]])

    def test_things_that_overlap_but_differ_are_both_told(self):
        self.assertEqual(2, len(self.look(picture(), PHONE, [32, 32, 20, 10, .1, .8])["boxes"]))
        self.assertEqual(2, len(self.look(picture(), PHONE, [45, 32, 20, 10, .8, .1])["boxes"]))

    def test_a_phone_photo_is_turned_the_way_people_see_it(self):
        turned = Image.Exif()
        turned[0x0112] = 6
        found = self.look(picture(640, 320, exif=turned), PHONE)
        self.assertEqual((320, 640), (found["width"], found["height"]))

    def test_only_pictures_are_opened(self):
        for name, content in {"text": b"hello", "empty": b"", "gif": picture(kind="GIF").read()}.items():
            with self.subTest(name), self.assertRaisesRegex(files.Refused, "JPG, PNG"):
                self.look(io.BytesIO(content), PHONE)
        with self.assertRaisesRegex(files.Refused, "quá lớn|JPG, PNG"):
            self.look(picture(8000, 7000, "PNG"), PHONE)


if __name__ == "__main__":
    unittest.main()
