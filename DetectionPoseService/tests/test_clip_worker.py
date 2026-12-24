import json
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import numpy as np

    from app.infrastructure.clip_encoder import encode_clip
    from app.infrastructure.evidence_store import ROOT, evidence_file
    from app.streaming.buffer import FrameBuffer
    from app.workers.clip_worker import ClipWorker


NO_FFMPEG = shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None


class MemoryRedis:
    """The few Redis commands the worker uses, with IDs like the real ones."""

    def __init__(self):
        self.keys, self.messages, self.lose_next_transaction = {}, [], False

    def get(self, key):
        return self.keys.get(key)

    def set(self, key, value):
        self.keys[key] = value

    def exists(self, key):
        return int(key in self.keys)

    def renamenx(self, old, new):
        if new in self.keys:
            return False
        self.keys[new] = self.keys.pop(old)
        return True

    def xadd(self, _stream, fields, **_):
        self.messages.append((f"{len(self.messages) + 1}-0", fields))

    def xrevrange(self, _stream, count):
        return self.messages[::-1][:count]

    def xread(self, streams, count, block):
        (stream, cursor), = streams.items()
        found = [item for item in self.messages if int(item[0][:-2]) > int(cursor.split("-")[0])]
        if not found:
            time.sleep(0.02)
        return [(stream, found[:count])] if found else []

    def pipeline(self, transaction):
        assert transaction
        return Transaction(self)

    def answers(self):
        payloads = [json.loads(fields["payload"]) for _, fields in self.messages if fields["payload"][0] == "{"]
        return [(item["alertId"], item["clipUrl"]) for item in payloads if item.get("event") == "lv.clip.done"]


class Transaction:
    def __init__(self, redis):
        self.redis, self.calls = redis, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def xadd(self, *args, **kwargs):
        self.calls.append(lambda: self.redis.xadd(*args, **kwargs))

    def set(self, *args):
        self.calls.append(lambda: self.redis.set(*args))

    def execute(self):
        if self.redis.lose_next_transaction:
            self.redis.lose_next_transaction = False
            raise ConnectionError("redis restarted")
        for call in self.calls:
            call()


def job(alert_id, start=0.0, end=4.0, camera="cam"):
    def text(seconds):
        return datetime.fromtimestamp(1_700_000_000 + seconds, timezone.utc).isoformat()
    return {"payload": json.dumps({"event": "lv.clip.requested", "alertId": alert_id, "cameraId": camera,
                                   "from": text(start), "to": text(end)})}


@unittest.skipIf(MISSING, SKIP_REASON)
class ClipWorkerTests(unittest.TestCase):
    def setUp(self):
        self.redis = MemoryRedis()
        self.buffer = FrameBuffer()
        for index in range(20):
            self.buffer.add(1_700_000_000 + index / 5, np.full((91, 161, 3), index * 10, np.uint8))

    def run_until(self, done, cut=None):
        worker = ClipWorker(SimpleNamespace(workers={"cam": SimpleNamespace(buffer=self.buffer)}), self.redis)
        if cut:
            worker.cut = cut
        worker.start()
        deadline = time.monotonic() + 15
        while not done() and time.monotonic() < deadline:
            time.sleep(0.02)
        worker.stop()
        self.assertTrue(done(), self.redis.messages)

    def started_before(self):
        """The service has run once, so its position is stored."""
        self.run_until(lambda: self.redis.keys)

    def test_position_stored_under_the_old_service_name_is_kept(self):
        for name in ("answered", "asked while the service was replaced"):
            self.redis.xadd("jobs", job(name))
        self.redis.keys["detection-sitting:clip:last_id"] = "1-0"
        self.run_until(self.redis.answers, cut=lambda _: "/new.mp4")
        self.assertEqual([("asked while the service was replaced", "/new.mp4")], self.redis.answers())
        self.assertEqual(["detection-pose:clip:last_id"], list(self.redis.keys))

    @unittest.skipIf(NO_FFMPEG, "needs ffmpeg and ffprobe on PATH")
    def test_clip_is_h264_and_can_be_downloaded(self):
        self.started_before()
        self.redis.xadd("jobs", job("a1"))
        self.run_until(self.redis.answers)
        (alert_id, url), = self.redis.answers()
        self.assertEqual("a1", alert_id)
        path = evidence_file(url.removeprefix("/detect/pose/evidence/"))
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,pix_fmt,width,height",
                                "-of", "csv=p=0", str(path)], capture_output=True, text=True)
        self.assertEqual("h264,160,90,yuv420p", probe.stdout.strip())
        self.assertEqual([], list(path.parent.glob("*.part")))

    def test_request_sent_while_service_was_down_is_answered(self):
        self.started_before()
        self.redis.xadd("jobs", job("a1", camera="gone"))
        self.run_until(self.redis.answers)
        self.assertEqual([("a1", None)], self.redis.answers())

    def test_answered_request_is_not_repeated_after_restart(self):
        self.started_before()
        self.redis.xadd("jobs", job("a1"))
        self.run_until(self.redis.answers, cut=lambda _: "/good.mp4")
        self.redis.xadd("jobs", job("a2"))
        self.run_until(lambda: len(self.redis.answers()) >= 2, cut=lambda _: None)
        self.assertEqual([("a1", "/good.mp4"), ("a2", None)], self.redis.answers())

    def test_shutdown_right_after_cutting_keeps_the_good_clip(self):
        self.started_before()
        self.redis.xadd("jobs", job("a1"))
        worker = ClipWorker(SimpleNamespace(workers={}), self.redis)

        def cut_during_shutdown(_):
            worker.stop_event.set()
            return "/good.mp4"

        worker.cut = cut_during_shutdown
        worker.run()
        self.redis.xadd("jobs", job("a2"))
        self.run_until(lambda: len(self.redis.answers()) >= 2, cut=lambda _: None)
        self.assertEqual([("a1", "/good.mp4"), ("a2", None)], self.redis.answers())

    def test_shutdown_while_waiting_leaves_the_request_for_the_next_start(self):
        self.started_before()
        self.redis.xadd("jobs", job("a1"))
        worker = ClipWorker(SimpleNamespace(workers={}), self.redis)

        def interrupted(_):
            worker.stop_event.set()

        worker.cut = interrupted
        worker.run()
        self.assertEqual([], self.redis.answers())
        self.run_until(self.redis.answers, cut=lambda _: "/good.mp4")
        self.assertEqual([("a1", "/good.mp4")], self.redis.answers())

    def test_failed_cut_answers_null_and_next_job_still_runs(self):
        self.started_before()
        self.redis.xadd("jobs", job("bad"))
        self.redis.xadd("jobs", {"payload": "not json"})
        self.redis.xadd("jobs", {"payload": "[]"})
        self.redis.xadd("jobs", job("good"))

        def cut(request):
            if request["alertId"] == "bad":
                raise RuntimeError("FFmpeg failed")
            return "/good.mp4"

        with self.assertLogs("app.workers.clip_worker", "ERROR"):
            self.run_until(lambda: len(self.redis.answers()) >= 2, cut=cut)
        self.assertEqual([("bad", None), ("good", "/good.mp4")], self.redis.answers())

    def test_lost_redis_transaction_is_retried(self):
        self.started_before()
        self.redis.xadd("jobs", job("a1"))
        self.redis.lose_next_transaction = True
        with self.assertLogs("app.workers.clip_worker", "ERROR"):
            self.run_until(self.redis.answers, cut=lambda _: "/good.mp4")
        self.assertEqual([("a1", "/good.mp4")], self.redis.answers())

    def test_very_first_run_skips_old_history(self):
        self.redis.xadd("jobs", job("old"))
        self.started_before()
        self.redis.xadd("jobs", job("new"))
        self.run_until(self.redis.answers, cut=lambda _: None)
        self.assertEqual([("new", None)], self.redis.answers())

    @unittest.skipIf(NO_FFMPEG, "needs ffmpeg and ffprobe on PATH")
    def test_broken_frames_raise_and_leave_no_file(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                encode_clip([b"not a jpeg"] * 3, 5, Path(folder) / "clip.mp4")
            self.assertEqual([], list(Path(folder).iterdir()))


@unittest.skipIf(MISSING, SKIP_REASON)
class EvidenceFileTests(unittest.TestCase):
    def test_only_evidence_can_be_downloaded(self):
        for name in ("2026-01-01/photo.jpg", ".state/running-cameras.json"):
            (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / name).write_text("x", encoding="utf-8")
            self.addCleanup((ROOT / name).unlink)
        self.assertTrue(evidence_file("2026-01-01/photo.jpg").is_file())
        for hidden in (".state/running-cameras.json", "2026-01-01/../.state/running-cameras.json", "../outside"):
            with self.assertRaises(FileNotFoundError, msg=hidden):
                evidence_file(hidden)


if __name__ == "__main__":
    unittest.main()
