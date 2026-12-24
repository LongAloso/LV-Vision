import threading
import time
import unittest
from unittest import mock

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import numpy as np

    from app.application import detection_pipeline
    from app.inference.detector import PoseDetection
    from app.streaming import reader
    from app.streaming.latest_frame import Frame
    from app.streaming.reader import StreamWorker


ZONE = [[0, 0], [160, 0], [160, 90], [0, 90]]
SCENARIOS = [{"id": "s1", "behaviorCode": "PERSON_SITTING", "behaviorVersion": "v2", "zoneId": "z1", "zonePolygon": ZONE}]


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
    def test_a_camera_that_shows_nothing_is_reported_while_connected(self):
        worker = StreamWorker("cam", {"rtspUrl": "x"}, Detector(), CameraClient())
        threading.Timer(1.0, lambda: (seen.append(worker.counters()["blind"]), worker.stop_event.set())).start()
        seen = [worker.counters()["blind"]]
        with mock.patch.multiple("app.streaming.scene", CHECK_SECONDS=.1, BLIND_SECONDS=.3):
            worker._consume(QueueingCamera(25), 0.1)
        self.assertEqual([False, True, False], [*seen, worker.counters()["blind"]])

    def test_a_moved_camera_is_reported_and_the_video_break_reaches_the_view(self):
        view = mock.Mock(moved=True)
        worker = StreamWorker("cam", {"rtspUrl": "x"}, Detector(), CameraClient(), view)
        worker._consume(QueueingCamera(25, frames=10), 0.04)
        self.assertTrue(worker.counters()["moved"])
        self.assertGreater(view.update.call_count, 3)
        self.assertEqual("pause", view.method_calls[-1][0])

    def run_worker(self, camera, detector, seconds, client=None):
        worker = StreamWorker("cam", {"rtspUrl": "x"}, detector, client or CameraClient())
        threading.Timer(seconds, worker.stop_event.set).start()
        worker.scenarios = SCENARIOS
        worker._consume(camera, 0.2)
        return worker

    def test_zones_outside_their_hours_rest_without_a_reconnect(self):
        resting = {**SCENARIOS[0], "schedule": {"days": [1], "start": "08:00", "end": "09:00"}}
        worker = StreamWorker("cam", {"rtspUrl": "x", "scenarios": [resting]}, Detector(), CameraClient())
        monday = 1_797_818_400.0  # 2026-12-21 09:00 in Vietnam: one second earlier the zone is still on
        clock = iter([monday - 1] * 5 + [monday] * 5 + [monday + 7 * 86400 - 1] * 5)
        with mock.patch.object(reader.FrameGrabber, "next_frame", side_effect=lambda timeout: (
                Frame(np.zeros((90, 160, 3), np.uint8), next(clock, None) or worker.stop_event.set() or 0.0))):
            seen = []
            with mock.patch.object(worker, "_analyze", side_effect=lambda frame, zones: seen.append(frame.read_at)):
                worker._consume(QueueingCamera(25), 0.01)
        self.assertEqual([monday - 1] * 5 + [monday + 7 * 86400 - 1] * 5, seen)
        self.assertEqual(0, worker.counters()["reconnects"])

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

    def test_zones_change_without_touching_the_connection(self):
        runtime = {"rtspUrl": "x", "targetFps": 5}
        camera, detector = QueueingCamera(25), Detector()
        worker = StreamWorker("cam", runtime, detector, CameraClient())
        steps = []

        def change():
            steps.append((len(detector.frames), worker.latest_preview()))
            self.assertTrue(worker.apply({**runtime, "scenarios": SCENARIOS}))
            time.sleep(1.5)
            steps.append((len(detector.frames), worker.preview_jpeg))
            self.assertTrue(worker.apply({**runtime, "scenarios": []}))
            time.sleep(1)
            steps.append((len(detector.frames), worker.preview_jpeg))
            worker.stop_event.set()

        threading.Timer(1, change).start()
        worker._consume(camera, 0.2)
        self.assertEqual(0, steps[0][0])
        self.assertGreaterEqual(steps[1][0], 4)
        self.assertIsNotNone(steps[1][1])
        self.assertLessEqual(steps[2][0], steps[1][0] + 1)
        self.assertIsNone(steps[2][1])  # an old picture must not stay on screen as if it were live
        self.assertEqual(1, worker.connections)

    def test_only_connection_changes_need_a_new_worker(self):
        runtime = {"rtspUrl": "x", "targetFps": 5, "scenarios": []}
        worker = StreamWorker("cam", runtime, Detector(), CameraClient())
        self.assertFalse(worker.apply({**runtime, "rtspUrl": "y"}))
        self.assertFalse(worker.apply({**runtime, "targetFps": 10}))
        self.assertTrue(worker.apply({**runtime, "cameraName": "Renamed"}))

    def test_slow_camera_service_does_not_delay_analysis(self):
        client, detector = CameraClient(seconds=1), Detector()
        worker = StreamWorker("cam", {"rtspUrl": "x"}, detector, client)
        worker.status.start()
        threading.Timer(7.2, worker.stop_event.set).start()
        worker.scenarios = SCENARIOS
        worker._consume(QueueingCamera(25), 0.2)
        worker.status.close()
        times = [seen_at for seen_at, _ in detector.frames]
        self.assertLess(max(b - a for a, b in zip(times, times[1:])), 0.6)
        self.assertEqual([True, False], [status["isActive"] for status in client.sent])


@unittest.skipIf(MISSING, SKIP_REASON)
class CameraProblemTests(unittest.TestCase):
    """Plays reconnect attempts without waiting; `waits` holds the pauses in between."""

    def play(self, probes, openings=(), rounds=6, **runtime):
        worker = StreamWorker("cam", {"rtspUrl": "rtsp://user:fixture@camera/live", **runtime}, Detector(), CameraClient())
        self.log, self.waits, self.seen = [], [], []
        probes, openings = iter(probes), iter(openings)

        def probe(url):
            self.log.append("probe")
            self.probed = url
            return next(probes)

        def capture(url, *_):
            self.log.append("open")
            self.opened = url
            return mock.Mock(isOpened=mock.Mock(return_value=next(openings, False)))

        def wait(seconds):
            self.waits.append(seconds)
            self.seen.append(worker.counters()["problem"])
            if len(self.waits) >= rounds:
                worker.stop_event.set()
            return worker.stop_event.is_set()

        def consume(*_):
            self.log.append("video")

        with mock.patch.object(reader, "camera_problem", probe), \
                mock.patch.object(reader.cv2, "VideoCapture", capture), \
                mock.patch.object(worker, "_consume", consume), \
                mock.patch.object(worker, "_pause", wait):
            worker.run()
        return worker

    def test_wrong_password_is_tried_rarely_so_the_camera_does_not_lock_itself(self):
        self.play(["wrong_credentials"] * 6)
        self.assertEqual([60, 300, 900, 900, 900, 900], self.waits)
        self.assertEqual(["probe"] * 6, self.log)  # one login per try, never a second to open it
        self.assertEqual({"wrong_credentials"}, set(self.seen))

    def test_behind_a_video_gateway_the_camera_itself_is_asked_first(self):
        # The gateway cannot tell a wrong password from a missing camera, and would repeat it.
        self.play([None], openings=[True], rounds=1, probeUrl="rtsp://user:fixture@camera/direct")
        self.assertEqual(("rtsp://user:fixture@camera/direct", "rtsp://user:fixture@camera/live"),
                         (self.probed, self.opened))
        self.play(["wrong_credentials"], rounds=1, probeUrl="rtsp://user:fixture@camera/direct")
        self.assertEqual(["probe"], self.log)

    def test_unplugged_camera_is_tried_often(self):
        self.play(["unreachable"] * 6)
        self.assertEqual([2, 5, 10, 15, 15, 15], self.waits)

    def test_new_reason_starts_its_own_schedule(self):
        self.play(["unreachable", "unreachable", "wrong_credentials", "wrong_credentials", "unreachable", "unreachable"])
        self.assertEqual([2, 5, 60, 300, 2, 5], self.waits)

    def test_problem_clears_when_the_camera_is_back(self):
        self.play(["unreachable", None, None], openings=[True, True], rounds=3)
        self.assertEqual(["probe", "probe", "open", "video", "probe", "open", "video"], self.log)
        self.assertEqual(["unreachable", None, None], self.seen)

    def test_camera_that_answers_but_cannot_be_opened_is_still_a_problem(self):
        self.play([None] * 6)
        self.assertEqual([2, 5, 10, 15, 15, 15], self.waits)
        self.assertEqual({"unknown"}, set(self.seen))

    def test_next_try_is_told_and_stop_does_not_wait_for_it(self):
        worker = StreamWorker("cam", {"rtspUrl": "rtsp://camera/live"}, Detector(), CameraClient())
        with mock.patch.object(reader, "camera_problem", return_value="wrong_credentials"), \
                mock.patch.object(reader.cv2, "VideoCapture",
                                  return_value=mock.Mock(isOpened=mock.Mock(return_value=False))):
            worker.start()
            deadline = time.monotonic() + 3
            while worker.counters()["problem"] is None and time.monotonic() < deadline:
                time.sleep(0.01)
            time.sleep(0.05)
            self.assertTrue(55 <= worker.counters()["retryInSec"] <= 60, worker.counters())
            started = time.monotonic()
            worker.stop()
            self.assertLess(time.monotonic() - started, 2)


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

    def test_adding_or_moving_a_zone_does_not_repeat_the_alert(self):
        worker = self.worker(person())
        image = np.zeros((90, 160, 3), np.uint8)
        moved = {**SCENARIOS[0], "zonePolygon": [[0, 0], [150, 0], [150, 90], [0, 90]]}
        added = {**SCENARIOS[0], "id": "s2", "zoneId": "z2"}
        for index in range(300):
            zones = SCENARIOS if index < 100 else [moved, added]
            worker._analyze(Frame(image, 1_800_000_000.0 + index / 5), zones)
        self.assertEqual(["z1", "z2"], [event.zoneId for event in self.events])

    def test_removed_zone_forgets_its_episodes(self):
        worker = self.worker(person())
        self.play(worker, 15)
        worker._analyze(Frame(np.zeros((90, 160, 3), np.uint8), 1_800_000_016.0),
                        [{**SCENARIOS[0], "id": "s2"}])
        self.assertEqual({"s2"}, set(worker.episodes))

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
