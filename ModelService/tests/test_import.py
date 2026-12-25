"""Datasets labelled elsewhere, and our own downloads coming back. Needs an empty database, see test_datasets.py."""

import io
import json
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import test_datasets
from app import picture, pictures
from test_datasets import box, photo


class PlainTests(unittest.TestCase):
    """Which files are kept as they are."""

    def test_only_what_holds_nothing_but_the_picture(self):
        from PIL import Image
        noise = Image.effect_noise((300, 200), 80).convert("RGB")
        def saved(**options):
            file = io.BytesIO()
            noise.save(file, "JPEG", **options)
            return file.getvalue()
        exif = Image.Exif()
        exif[0x010F] = "PHONE"
        self.assertTrue(picture.is_plain(saved()))
        self.assertTrue(picture.is_plain(saved(quality=92, optimize=True, restart_marker_blocks=4)))
        for wrong in (saved(comment=b"x"), saved(exif=exif), saved(icc_profile=b"x" * 200), saved() + b"PK more", saved()[:-2], saved()[:300], b"", b"\xff\xd8\xff"):
            self.assertFalse(picture.is_plain(wrong))


@unittest.skipIf(not test_datasets.TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class ImportTests(test_datasets.ReleaseTests):
    def bring(self, dataset, shots, head=None, **changes):
        """`shots`: (content, source, part, labels)"""
        about = [{"size": len(content), "source": source, "part": part, "sure": True, "labels": labels, **changes} for content, source, part, labels in shots]
        content = (json.dumps(about).encode() if head is None else head) + b"\n" + b"".join(shot[0] for shot in shots)
        return self.client.post(f"/api/datasets/{dataset}/import", files={"file": ("group", content)})

    def brought(self, dataset, shots, **changes):
        answer = self.bring(dataset, shots, **changes)
        self.assertEqual(200, answer.status_code, answer.text)
        return {key: value for key, value in answer.json().items() if value}

    def test_a_download_comes_back_the_same(self):
        first = self.dataset()
        self.approved(first, ["a", "a", "a", "a", "Bếp 1/2", "c"], boxes=[box(10.3, 20, 333.3, 639.9), box(0, 0, 77.7, 50, kind=1)])
        made = self.release(first)
        archive, _ = self.unpacked(made)
        sources, shots = json.loads(archive.read("sources.json")), []
        folders = {"train": "LEARN", "val": "CHECK", "test": "EXAM"}
        for name in archive.namelist():
            if name.startswith("images/"):
                lines = archive.read(name.replace("images", "labels").replace(".jpg", ".txt")).decode().splitlines()
                shots.append((archive.read(name), sources[Path(name).stem], folders[name.split("/")[1]],
                              [[int(line.split()[0]), *map(float, line.split()[1:])] for line in lines]))
        self.assertEqual({"same": 6}, self.brought(first, shots))
        second = self.dataset(name="Lấy lại")
        self.assertEqual({"added": 6}, self.brought(second, shots))
        self.assertEqual({"same": 6}, self.brought(second, shots))  # broke off and chosen again
        again, _ = self.unpacked(self.release(second))
        self.assertEqual(sorted(archive.namelist()), sorted(again.namelist()))
        for name in archive.namelist():
            if name != "about.json":
                self.assertEqual(archive.read(name), again.read(name), name)
        about = lambda dataset: sorted((shot["source"], str(shot["boxes"]), shot["state"]) for shot in self.look(dataset))
        self.assertEqual(about(first), about(second))

    def test_what_nobody_labelled_and_what_was_unreadable_is_left_to_a_person(self):
        dataset = self.dataset()
        self.assertEqual({"added": 3}, self.brought(dataset, [(photo(1), "x", None, None), (photo(2), "x", None, []), (photo(3), "x", None, [[1, .5, .5, .5, .5]])]))
        self.assertEqual({"added": 1, "unsure": 1}, self.brought(dataset, [(photo(4), "x", None, [])], sure=False))
        self.assertEqual({"added": 2, "unsure": 2}, self.brought(dataset, [(photo(5), "x", None, [[2, .5, .5, .5, .5], [0, .5, .5, .5, .5]]), (photo(6), "x", None, [[0, .5, .5, .001, .5]])]))
        shots = self.look(dataset)
        self.assertEqual(["NEW", "APPROVED", "APPROVED", "UNSURE", "UNSURE", "UNSURE"], [shot["state"] for shot in shots])
        self.assertEqual([box(160, 160, 480, 480, kind=1)], shots[2]["boxes"])
        self.assertEqual((None, "Người thử"), (shots[0]["reviewedBy"], shots[1]["reviewedBy"]))

    def test_a_source_that_was_learned_from_does_not_become_an_exam(self):
        dataset = self.dataset()
        self.brought(dataset, [(photo(1), "Nhà", "LEARN", [])])
        self.assertEqual({"added": 1, "otherPart": 1}, self.brought(dataset, [(photo(2), "nha", "EXAM", [])]))

    def test_broken_pictures_do_not_hold_up_the_others(self):
        dataset = self.dataset()
        shots = [(photo(1), "x", None, []), (b"nothing", "x", None, []), (photo(1), "x", None, []), (photo(2), "x", None, []), (photo(3, kind="GIF"), "x", None, [])]
        answer = self.brought(dataset, shots)
        self.assertEqual((2, 1, [1, 4]), (answer["added"], answer["same"], [item["number"] for item in answer["refused"]]))
        # One that takes the whole process along.
        real = pictures.output_apart
        def killed(module, many, folder, first, count, seconds):
            return b"".join(real(module, many, folder, first, count, seconds=seconds).splitlines(True)[:2 if first == "0" else None])
        with mock.patch.object(pictures, "output_apart", killed):
            answer = self.brought(dataset, [(photo(shade), "x", None, []) for shade in range(10, 15)])
        self.assertEqual((4, [2]), (answer["added"], [item["number"] for item in answer["refused"]]))
        self.assertEqual([], list((pictures.FOLDER / ".arriving").iterdir()))

    def test_what_is_no_group_and_who_may_not(self):
        dataset, one = self.dataset(), (photo(1), "x", None, [])
        for head in (b"", b"[]", b"{}", b"[{}]", json.dumps([{"size": 5, "source": "x", "sure": True, "labels": []}]).encode()):
            self.assertEqual(422, self.bring(dataset, [one], head=head).status_code, head)
        self.assertEqual(422, self.bring(dataset, [one] * 51).status_code)
        self.assertEqual(422, self.bring(dataset, [(photo(1), "?!", None, [])]).status_code)
        self.assertEqual(422, self.bring(dataset, [(photo(1), "x", None, [[0, .5, .5, .1, .1]] * 301)]).status_code)
        self.assertEqual(404, self.bring("set-nothing", [one]).status_code)
        with mock.patch.object(pictures, "MAX_TOTAL_BYTES", 0):
            self.assertIn("đã dùng hết", self.bring(dataset, [one]).json()["message"])
        self.permissions = {"Model.Read"}
        self.assertEqual(403, self.bring(dataset, [one]).status_code)
        self.assertEqual([], self.look(dataset))


# The cases inherited from ReleaseTests run in their own file.
for name in [name for name in dir(test_datasets.ReleaseTests) if name.startswith("test_")]:
    setattr(ImportTests, name, None)
del name

if __name__ == "__main__":
    unittest.main()
