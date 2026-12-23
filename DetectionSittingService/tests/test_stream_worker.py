import threading
import time
import unittest
from unittest import mock

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import numpy as np

    from app.application import detection_pipeline
    from app.inference.detector import PoseDetection
    from app.streaming.latest_frame import Frame
    from app.streaming.reader import StreamWorker


ZONE = [[0, 0], [160, 0], [160, 90], [0, 90]]
SCENARIOS = [{"id": "s1", "behaviorVersion": "v2", "zoneId": "z1", "zonePolygon": ZONE}]


class QueueingCamera:
    """Like FFmpeg over TCP: frames nobody reads wait in a queue instead of disappearing."""

    def __init__(self, fps: float, frames: int = 10_000) -> None:
        self.fps, self.frames, self.index, self.started = fps, frames, 0, time.time()
        self.released = threading.Event()

    def grab(self) -> bool:
        if self.index >= self.frames:
            return False
        self.made_at = self.started + self.index / self.fps
        time.sleep(max(0.0, self.made_at - time.time()))
        self.index += 1
        return True

    def retrieve(self):
        image = np.zeros((90, 160, 3), np.uint8)
        image[0, 0] = divmod(self.index - 1, 256) + (0,)
        return True, image

    def release(self) -> None:
        self.released.set()


def person(posture="SITTING", confidence=0.9, x=10):
    return PoseDetection([x, 10, 40, 60], [[0, 0]] * 17, confidence, posture, False, None,
                         80.0, 90.0, (x + 20.0, 40.0))


class Detector:
    def __init__(self, seconds: float = 0.0, people=None) -> None:
        self.seconds, self.people = seconds, people if people is not None else [person()]
        self.frames = []

    def infer(self, image, **_):
        self.frames.append((time.time(), int(image[0, 0, 0]) * 256 + int(image[0, 0, 1])))
        time.sleep(self.seconds)
        return self.people


class CameraClient:
    def __init__(self, seconds: float = 0.0) -> None:
        self.seconds, self.sent = seconds, []

    def update_status(self, _camera_id, payload):
        time.sleep(self.seconds)
        self.sent.append(payload)


@unittest.skipIf(MISSING, SKIP_REASON)
class LiveReadingTests(unittest.TestCase):
    def run_worker(self, camera, detector, seconds, client=None):
        worker = StreamWorker("cam", {"rtspUrl": "x"}, detector, client or CameraClient())
        threading.Timer(seconds, worker.stop_event.set).start()
        worker._consume(camera, 0.2, SCENARIOS)
        return worker

    def test_slow_ai_still_sees_live_frames(self):
        camera, detector = QueueingCamera(25), Detector(0.5)
        worker = self.run_worker(camera, detector, 4)
        ages = [seen_at - (camera.started + index / 25) for seen_at, index in detector.frames]
        self.assertGreaterEqual(len(ages), 6)
        self.assertLess(max(ages), 0.2)
        counters = worker.counters()
        self.assertEqual(len(ages), counters["framesAnalyzed"])
        self.assertGreater(counters["framesReceived"], 80)
        self.assertEqual(counters["framesReceived"] - len(ages), counters["framesDropped"])

    def test_fast_ai_holds_the_target_rate_and_fills_the_clip_buffer(self):
        detector = Detector()
        worker = self.run_worker(QueueingCamera(25), detector, 4)
        self.assertTrue(17 <= len(detector.frames) <= 22, len(detector.frames))
        self.assertTrue(17 <= len(worker.buffer) <= 22, len(worker.buffer))

    def test_ended_stream_releases_the_camera_and_returns(self):
        camera = QueueingCamera(25, frames=10)
        started = time.monotonic()
        worker = self.run_worker(camera, Detector(), 5)
        self.assertLess(time.monotonic() - started, 3)
        self.assertTrue(camera.released.is_set())
        self.assertFalse(worker.connected)
        self.assertEqual(10, worker.counters()["framesReceived"])

    def test_slow_camera_service_does_not_delay_analysis(self):
        client, detector = CameraClient(seconds=1), Detector()
        worker = StreamWorker("cam", {"rtspUrl": "x"}, detector, client)
        worker.status.start()
        threading.Timer(7.2, worker.stop_event.set).start()
        worker._consume(QueueingCamera(25), 0.2, SCENARIOS)
        worker.status.close()
        times = [seen_at for seen_at, _ in detector.frames]
        self.assertLess(max(b - a for a, b in zip(times, times[1:])), 0.6)
        self.assertEqual([True, False], [status["isActive"] for status in client.sent])


@unittest.skipIf(MISSING, SKIP_REASON)
class SittingEventTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        patcher = mock.patch.object(detection_pipeline, "publish_behavior", self.events.append)
        patcher.start()
        self.addCleanup(patcher.stop)

    def play(self, worker, seconds, start=1_800_000_000.0):
        image = np.zeros((90, 160, 3), np.uint8)
        for index in range(round(seconds * 5)):
            worker._analyze(Frame(image, start + index / 5), SCENARIOS)

    def worker(self, *people):
        return StreamWorker("cam", {"rtspUrl": "x"}, Detector(people=list(people)), CameraClient())

    def test_one_minute_of_sitting_is_one_event_dated_by_the_frame(self):
        self.play(self.worker(person()), 60)
        self.assertEqual(1, len(self.events))
        event = self.events[0]
        self.assertEqual(1_800_000_010.0, event.detectedAt.timestamp())
        self.assertEqual(("z1", "v2", "PERSON_SITTING", "SITTING", True),
                         (event.zoneId, event.behaviorVersion, event.behaviorCode, event.posture, event.inZone))
        self.assertEqual((1, 10.0, 0), tuple(event.metrics[key] for key in ("trackId", "dwellSec", "repeat")))
        self.assertTrue(event.metrics["episodeId"].startswith("ep-"))
        self.assertEqual(("ANY", "POSTURE_STATE"), (event.metrics["zoneMode"], event.metrics["template"]))

    def test_two_people_are_two_events_with_their_own_boxes(self):
        self.play(self.worker(person(x=10), person(x=100)), 15)
        self.assertEqual([[10, 10, 40, 60], [100, 10, 40, 60]], sorted(event.bbox for event in self.events))

    def test_weak_box_posture_is_not_trusted(self):
        worker = self.worker(person())
        self.play(worker, 1)
        worker.detector.people = [person(confidence=0.2)]
        self.play(worker, 30, start=1_800_000_001.0)
        self.assertEqual([], self.events)

    def test_reconnect_does_not_repeat_the_alert(self):
        worker = self.worker(person())
        self.play(worker, 15)
        self.play(worker, 30, start=1_800_000_020.0)
        self.assertEqual(1, len(self.events))

    def test_redis_outage_delays_the_event_but_does_not_lose_or_crash(self):
        failures = [ConnectionError("redis down")] * 2

        def flaky(event):
            if failures:
                raise failures.pop()
            self.events.append(event)

        with mock.patch.object(detection_pipeline, "publish_behavior", flaky), \
                self.assertLogs("app.streaming.reader", "ERROR"):
            self.play(self.worker(person()), 60)
        self.assertEqual([20.0], [event.metrics["dwellSec"] for event in self.events])


if __name__ == "__main__":
    unittest.main()
