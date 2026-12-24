import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    import httpx

    from app.infrastructure.running_cameras import RunningCameras
    from app.streaming import manager as manager_module
    from app.streaming.manager import StreamManager


class Worker:
    """Stands in for StreamWorker: a thread that lives until it is stopped."""

    def __init__(self, camera_id, runtime, _detector, _client, view):
        self.view = view
        self.camera_id, self.runtime, self.connected, self.buffer = camera_id, runtime, False, []
        self.applied = []
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.done.wait, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.done.set()
        self.thread.join()

    def apply(self, runtime):
        if runtime["rtspUrl"] != self.runtime["rtspUrl"]:
            return False
        self.applied.append(runtime["scenarios"])
        return True

    def counters(self):
        return {}


class CameraService:
    def __init__(self):
        self.failures: dict[str, Exception] = {}
        self.on_request = lambda camera_id: None
        self.url, self.scenarios = "rtsp://camera", []

    def get_runtime(self, camera_id):
        self.on_request(camera_id)
        if camera_id in self.failures:
            raise self.failures[camera_id]
        return {"rtspUrl": self.url, "scenarios": self.scenarios}


def http_error(status):
    request = httpx.Request("GET", "http://camera-service")
    return httpx.HTTPStatusError("failed", request=request, response=httpx.Response(status, request=request))


@unittest.skipIf(MISSING, SKIP_REASON)
class RestartTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "running.json"
        patcher = mock.patch.object(manager_module, "StreamWorker", Worker)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.service = CameraService()

    def boot(self, capacity=2):
        """A freshly started service that knows only what is on disk."""
        manager = StreamManager(None, self.service, capacity, RunningCameras(self.file))
        self.addCleanup(manager.stop_all)
        return manager

    def running(self, manager):
        return sorted(item["cameraId"] for item in manager.statuses() if item["running"])

    def test_running_camera_comes_back_after_a_restart(self):
        before = self.boot()
        before.start("cam-1")
        before.stop_all()
        after = self.boot()
        after.resume()
        self.assertEqual(["cam-1"], self.running(after))

    def test_power_cut_without_shutdown_also_comes_back(self):
        self.boot().start("cam-1")
        after = self.boot()
        after.resume()
        self.assertEqual(["cam-1"], self.running(after))

    def test_camera_stopped_by_a_person_stays_stopped(self):
        before = self.boot()
        before.start("cam-1")
        before.stop("cam-1")
        after = self.boot()
        after.resume()
        self.assertEqual([], self.running(after))

    def test_camera_can_be_stopped_before_it_has_come_back(self):
        self.boot().start("cam-1")
        after = self.boot()
        after.stop("cam-1")
        after.resume()
        self.assertEqual([], self.running(after))

    def test_stop_during_the_restart_wins(self):
        self.boot().start("cam-1")
        after = self.boot()
        self.service.on_request = after.stop
        after.resume()
        self.assertEqual([], self.running(after))

    def test_camera_service_not_ready_is_tried_again(self):
        self.boot().start("cam-1")
        after = self.boot()
        for failure in (httpx.ConnectError("refused"), http_error(503), http_error(500)):
            self.service.failures["cam-1"] = failure
            after.resume()
            self.assertEqual([], self.running(after))
        self.service.failures.clear()
        after.resume()
        self.assertEqual(["cam-1"], self.running(after))

    def test_deleted_camera_is_forgotten(self):
        self.boot().start("cam-1")
        after = self.boot()
        self.service.failures["cam-1"] = http_error(404)
        after.resume()
        self.service.failures.clear()
        after.resume()
        self.assertEqual([], self.running(after))

    def test_one_broken_camera_does_not_hold_back_the_others(self):
        before = self.boot()
        before.start("cam-1")
        before.start("cam-2")
        after = self.boot()
        self.service.failures["cam-1"] = RuntimeError("unexpected")
        after.resume()
        self.assertEqual(["cam-2"], self.running(after))

    def test_crashed_worker_is_started_again(self):
        manager = self.boot()
        manager.start("cam-1")
        manager.workers["cam-1"].stop()
        self.assertEqual([], self.running(manager))
        manager.resume()
        self.assertEqual(["cam-1"], self.running(manager))

    def test_failed_start_is_not_remembered(self):
        manager = self.boot()
        self.service.failures["cam-1"] = http_error(503)
        with self.assertRaises(httpx.HTTPStatusError):
            manager.start("cam-1")
        self.service.failures.clear()
        manager.resume()
        self.assertEqual([], self.running(manager))

    def test_background_thread_brings_cameras_back_and_stops_with_the_service(self):
        self.boot().start("cam-1")
        after = self.boot()
        after.keep_running()
        deadline = time.monotonic() + 3
        while not self.running(after) and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(["cam-1"], self.running(after))
        after.stop_all()
        self.assertEqual([], self.running(after))
        self.assertFalse(after.keeper.is_alive())

    def test_unreadable_file_does_not_block_the_service(self):
        for content in ("{broken", '{"a": 1}', "[1, null]", ""):
            self.file.write_text(content, encoding="utf-8")
            manager = self.boot()
            manager.resume()
            self.assertEqual([], self.running(manager), content)
        manager.start("cam-1")
        self.assertEqual({"cam-1"}, RunningCameras(self.file).load())

    def test_full_disk_does_not_stop_the_camera_from_starting(self):
        manager = self.boot()
        with mock.patch.object(Path, "write_text", side_effect=OSError("disk full")):
            self.assertEqual("started", manager.start("cam-1"))
        self.assertEqual(["cam-1"], self.running(manager))

    def test_new_zones_reach_the_running_worker(self):
        manager = self.boot()
        manager.start("cam-1")
        worker = manager.workers["cam-1"]
        self.service.scenarios = ["new zone"]
        manager.refresh()
        self.assertEqual(["new zone"], worker.applied[-1])
        self.assertIs(worker, manager.workers["cam-1"])

    def test_pressing_start_on_a_running_camera_applies_changes_at_once(self):
        manager = self.boot()
        manager.start("cam-1")
        self.service.scenarios = ["new zone"]
        self.assertEqual("already_running", manager.start("cam-1"))
        self.assertEqual(["new zone"], manager.workers["cam-1"].applied[-1])

    def test_new_address_or_password_reconnects(self):
        manager = self.boot()
        manager.start("cam-1")
        old = manager.workers["cam-1"]
        self.service.url = "rtsp://other"
        manager.refresh()
        self.assertFalse(old.thread.is_alive())
        self.assertEqual("rtsp://other", manager.workers["cam-1"].runtime["rtspUrl"])
        self.assertEqual(["cam-1"], self.running(manager))

    def test_camera_service_down_leaves_the_camera_watching(self):
        manager = self.boot()
        manager.start("cam-1")
        worker = manager.workers["cam-1"]
        for failure in (httpx.ConnectError("refused"), http_error(503), RuntimeError("unexpected")):
            self.service.failures["cam-1"] = failure
            manager.refresh()
            self.assertEqual("already_running", manager.start("cam-1"))
        self.assertIs(worker, manager.workers["cam-1"])
        self.assertTrue(worker.thread.is_alive())

    def test_camera_service_lost_halfway_through_a_reconnect(self):
        manager = self.boot()
        manager.start("cam-1")
        self.service.url, calls = "rtsp://other", []

        def lose_second(camera_id):
            calls.append(camera_id)
            if len(calls) == 2:
                raise httpx.ConnectError("refused")

        self.service.on_request = lose_second
        manager.refresh()
        self.assertEqual([], self.running(manager))
        manager.resume()
        self.assertEqual(["cam-1"], self.running(manager))

    def test_camera_deleted_while_running_is_stopped_and_forgotten(self):
        manager = self.boot()
        manager.start("cam-1")
        self.service.failures["cam-1"] = http_error(404)
        manager.refresh()
        self.assertEqual([], self.running(manager))
        self.assertEqual(set(), RunningCameras(self.file).load())

    def test_the_view_of_a_camera_is_kept_until_the_camera_is_deleted(self):
        manager = self.boot()
        manager.start("cam-1")
        view = manager.workers["cam-1"].view.path
        view.parent.mkdir()
        view.write_bytes(b"view")
        self.service.url = "rtsp://other"
        manager.refresh()
        manager.stop("cam-1")
        manager.start("cam-1")
        manager.start("cam-2")
        self.assertEqual(view, manager.workers["cam-1"].view.path)
        self.assertNotEqual(view, manager.workers["cam-2"].view.path)
        self.assertTrue(view.exists())
        self.service.failures["cam-1"] = http_error(404)
        manager.refresh()
        self.assertFalse(view.exists())

    def test_accepting_the_view_needs_a_running_camera(self):
        manager = self.boot()
        manager.start("cam-1")
        manager.workers["cam-1"].view.moved = True
        self.assertTrue(manager.accept_view("cam-1"))
        self.assertFalse(manager.workers["cam-1"].view.moved)
        manager.stop("cam-1")
        self.assertFalse(manager.accept_view("cam-1"))

    def test_address_removed_from_a_running_camera_keeps_it_running(self):
        manager = self.boot()
        manager.start("cam-1")
        self.service.url = ""
        manager.refresh()
        self.assertEqual(["cam-1"], self.running(manager))


if __name__ == "__main__":
    unittest.main()
