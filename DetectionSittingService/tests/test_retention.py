import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    from app.workers import retention
    from app.workers.retention import RetentionWorker, clean

HANOI = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 23, 0, 30, tzinfo=HANOI)


@unittest.skipIf(MISSING, SKIP_REASON)
class RetentionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.outside = Path(folder.name) / "outside"
        self.root = Path(folder.name) / "evidence"
        self.outside.mkdir()
        self.root.mkdir()

    def add(self, *names):
        for name in names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"12345")

    def files(self):
        return sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob("*") if path.is_file())

    def test_thirty_days_are_kept_and_older_ones_deleted(self):
        self.add("2026-11-22/sitting-1.jpg", "2026-11-22/clip-1.mp4", "2026-11-22/clip-2.part",
                 "2026-11-23/sitting-2.jpg", "2026-12-23/clip-3.mp4")
        report = clean(self.root, NOW, delete=True)
        self.assertEqual(["2026-11-23/sitting-2.jpg", "2026-12-23/clip-3.mp4"], self.files())
        self.assertFalse((self.root / "2026-11-22").exists())
        self.assertEqual((3, 0, 0), (report["deletedFiles"], report["expiredFiles"], report["expiredBytes"]))

    def test_the_day_changes_at_midnight_in_vietnam(self):
        self.add("2026-11-22/sitting-1.jpg")
        self.assertEqual(0, clean(self.root, NOW - timedelta(hours=1), delete=False)["expiredFiles"])
        self.assertEqual(1, clean(self.root, NOW.astimezone(timezone.utc), delete=False)["expiredFiles"])

    def test_listing_deletes_nothing(self):
        self.add("2026-10-22/sitting-1.jpg", "2026-10-22/clip-1.mp4")
        report = clean(self.root, NOW, delete=False)
        self.assertEqual(2, len(self.files()))
        self.assertEqual((False, 2, 10, 0), (report["enabled"], report["expiredFiles"], report["expiredBytes"],
                                             report["deletedFiles"]))

    def test_anything_that_is_not_evidence_is_left_alone(self):
        names = ["2026-10-22/notes.txt", "2026-10-22/sub/sitting-1.jpg", ".state/running-cameras.json",
                 "old/sitting-1.jpg", "2026-10-22-copy/sitting-1.jpg", "2026-13-40/sitting-1.jpg", "sitting-1.jpg",
                 "20261022/sitting-1.jpg"]
        self.add(*names)
        clean(self.root, NOW, delete=True)
        self.assertEqual(sorted(names), self.files())

    def test_links_never_lead_outside(self):
        (self.outside / "sitting-1.jpg").write_bytes(b"x")
        try:
            (self.root / "2026-10-22").symlink_to(self.outside, target_is_directory=True)
        except OSError:
            self.skipTest("this account cannot create links")
        clean(self.root, NOW, delete=True)
        self.assertTrue((self.outside / "sitting-1.jpg").is_file())

    def test_one_locked_file_does_not_stop_the_rest(self):
        self.add("2026-10-22/sitting-1.jpg", "2026-10-22/sitting-2.jpg")
        real = Path.unlink

        def unlink(path, *args, **kwargs):
            if path.name == "sitting-1.jpg":
                raise PermissionError(path)
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", unlink):
            report = clean(self.root, NOW, delete=True)
        self.assertEqual(["2026-10-22/sitting-1.jpg"], self.files())
        self.assertEqual((1, 1), (report["deletedFiles"], report["expiredFiles"]))

    def test_missing_folder_is_not_an_error(self):
        self.assertEqual(0, clean(self.root / "none", NOW, delete=True)["expiredFiles"])

    def run_worker(self, **kwargs):
        worker = RetentionWorker(self.root, **kwargs)
        worker.start()
        state = self.root / ".state" / "retention.json"
        deadline = time.monotonic() + 3
        while not state.is_file() and time.monotonic() < deadline:
            time.sleep(0.01)
        worker.stop()
        self.assertFalse(worker.thread.is_alive())
        return json.loads(state.read_text(encoding="utf-8"))

    def test_worker_only_lists_unless_told_to_delete(self):
        self.add("2020-01-01/sitting-1.jpg")
        state = self.run_worker()
        self.assertEqual((False, 1, 30), (state["enabled"], state["expiredFiles"], state["keepDays"]))
        self.assertIn("2020-01-01/sitting-1.jpg", self.files())

    def test_worker_deletes_when_told_to(self):
        self.add("2020-01-01/sitting-1.jpg")
        self.assertTrue(self.run_worker(delete=True)["enabled"])
        self.assertEqual([".state/retention.json"], self.files())

    def test_only_the_exact_word_turns_deleting_on(self):
        for word, expected in (("delete", True), ("list", False), ("", False), ("true", False), ("DELETE ", False)):
            self.assertEqual(expected, retention.wants_delete(word), word)


if __name__ == "__main__":
    unittest.main()
