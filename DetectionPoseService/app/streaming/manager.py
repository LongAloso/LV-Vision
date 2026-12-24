import logging
import threading
from pathlib import Path

import httpx

from app.core.config import settings
from app.inference.detector import PoseDetector
from app.infrastructure.camera_client import CameraServiceClient
from app.infrastructure.running_cameras import RunningCameras
from app.streaming.reader import StreamWorker
from app.streaming.view import ViewWatch


LOG = logging.getLogger(__name__)
SYNC_SECONDS = 10


class StreamManager:
    """Runs one worker per camera that people turned on, keeps its settings current, and
    brings it back after a restart."""

    def __init__(self, detector: PoseDetector,
                 camera_client: CameraServiceClient | None = None,
                 capacity: int | None = None, saved: RunningCameras | None = None) -> None:
        self.detector = detector
        self.camera_client = camera_client or CameraServiceClient()
        self.capacity = capacity if capacity is not None else settings.stream_capacity
        self.saved = saved or RunningCameras(settings.evidence_dir / ".state" / "running-cameras.json")
        self.workers: dict[str, StreamWorker] = {}
        self.wanted = self.saved.load()
        self.lock = threading.Lock()
        self.closing = threading.Event()
        self.keeper = threading.Thread(target=self._keep_running, name="camera-keeper", daemon=True)

    def start(self, camera_id: str) -> str:
        """On a camera that already runs, take over changed zones right away."""
        state = self._launch(camera_id, asked=True)
        if state == "already_running":
            self._refresh(camera_id)
        return state

    def _launch(self, camera_id: str, *, asked: bool) -> str:
        with self.lock:
            refused = self._refusal(camera_id, asked)
        if refused:
            return refused
        runtime = self.camera_client.get_runtime(camera_id)
        if not runtime.get("rtspUrl", "").startswith(("rtsp://", "rtsps://")):
            raise ValueError("Camera không có RTSP URL")
        worker = StreamWorker(camera_id, runtime, self.detector, self.camera_client,
                              ViewWatch(self._view_file(camera_id)))
        with self.lock:
            refused = self._refusal(camera_id, asked)
            if refused:
                return refused
            self.workers[camera_id] = worker
            worker.start()
            if camera_id not in self.wanted:
                self.wanted.add(camera_id)
                self.saved.save(self.wanted)
        return "started"

    def _refusal(self, camera_id: str, asked: bool) -> str | None:
        if self.closing.is_set() or (not asked and camera_id not in self.wanted):
            return "not_wanted"
        if camera_id in self.workers:
            return "already_running"
        return "capacity_reached" if len(self.workers) >= self.capacity else None

    def stop(self, camera_id: str) -> bool:
        """Someone turned the camera off: it stays off after a restart too."""
        with self.lock:
            if camera_id in self.wanted:
                self.wanted.discard(camera_id)
                self.saved.save(self.wanted)
            worker = self.workers.pop(camera_id, None)
        if worker is None:
            return False
        worker.stop()
        return True

    def accept_view(self, camera_id: str) -> bool:
        """Someone checked that the camera looks the right way; its view is learned anew."""
        worker = self.workers.get(camera_id)
        if worker is None:
            return False
        worker.view.accept()
        return True

    def _view_file(self, camera_id: str) -> Path:
        return self.saved.path.parent / "views" / f"{camera_id}.npy"

    def _forget(self, camera_id: str) -> None:
        """The camera was deleted."""
        self.stop(camera_id)
        self._view_file(camera_id).unlink(missing_ok=True)

    def keep_running(self) -> None:
        """Start in the background: camera-service may need longer to boot than this service."""
        self.keeper.start()

    def _keep_running(self) -> None:
        while not self.closing.is_set():
            self.refresh()
            self.resume()
            self.closing.wait(SYNC_SECONDS)

    def resume(self) -> None:
        """Start every wanted camera that is not running. Safe to call again and again."""
        with self.lock:
            for camera_id, worker in list(self.workers.items()):
                if not worker.thread.is_alive():
                    LOG.error("Worker of camera %s died; starting it again", camera_id)
                    del self.workers[camera_id]
            missing = sorted(self.wanted - self.workers.keys())
        for camera_id in missing:
            try:
                state = self._launch(camera_id, asked=False)
                LOG.log(logging.WARNING if state == "started" else logging.INFO,
                        "Camera %s after restart: %s", camera_id, state)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    LOG.warning("Camera %s no longer exists; forgetting it", camera_id)
                    self._forget(camera_id)
                else:
                    LOG.warning("Cannot restart camera %s yet: %s", camera_id, exc.response.status_code)
            except Exception as exc:  # one bad camera must not hold back the others
                LOG.warning("Cannot restart camera %s yet: %s", camera_id, type(exc).__name__)

    def refresh(self) -> None:
        """Bring changes made in camera-service to the running workers."""
        for camera_id in list(self.workers):
            self._refresh(camera_id)

    def _refresh(self, camera_id: str) -> None:
        worker = self.workers.get(camera_id)
        if worker is None:
            return
        try:
            runtime = self.camera_client.get_runtime(camera_id)
            if not runtime.get("rtspUrl") or worker.apply(runtime):
                return
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                LOG.warning("Camera %s was deleted; stopping it", camera_id)
                self._forget(camera_id)
            return
        except Exception as exc:  # keep watching with the settings we have
            LOG.warning("Cannot refresh camera %s: %s", camera_id, type(exc).__name__)
            return
        LOG.warning("Connection of camera %s changed; reconnecting", camera_id)
        with self.lock:
            if self.workers.get(camera_id) is not worker:
                return
            del self.workers[camera_id]
        worker.stop()
        self.resume()  # tries again later when camera-service is lost in between

    def stop_all(self) -> None:
        """The service is shutting down: stop the workers but remember what was on."""
        self.closing.set()
        if self.keeper.ident is not None:
            self.keeper.join(timeout=10)
        with self.lock:
            workers, self.workers = list(self.workers.values()), {}
        for worker in workers:
            worker.stop()

    def statuses(self) -> list[dict]:
        with self.lock:
            return [{"cameraId": camera_id, "running": worker.thread.is_alive(),
                     "connected": worker.connected, "bufferedFrames": len(worker.buffer),
                     **worker.counters()}
                    for camera_id, worker in self.workers.items()]
