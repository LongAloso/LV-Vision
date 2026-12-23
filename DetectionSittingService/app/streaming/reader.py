import logging
import math
import os
import threading
import time
from collections import deque

import cv2
import httpx
import numpy as np

from app.application.detection_pipeline import publish_episode
from app.application.scenario_runtime import active_sitting_scenarios, target_fps
from app.core.config import settings
from app.domain.episode import Observation, SittingEpisodes
from app.domain.tracker import PersonTracker
from app.domain.zone import Point, point_in_polygon
from app.inference.detector import VISIBLE_CONFIDENCE, PoseDetection, SittingDetector
from app.infrastructure.camera_client import CameraServiceClient
from app.streaming.buffer import FrameBuffer
from app.streaming.latest_frame import Frame, FrameGrabber
from app.streaming.preview import annotate_preview
from app.streaming.status_reporter import StatusReporter


LOG = logging.getLogger(__name__)
# FFmpeg holds back one frame per extra decoder thread. OpenCV's default of one per CPU core
# measured 0.68 s behind a 25 fps camera on 16 cores; two threads measured 0.12 s.
DECODER_THREADS = 2


class StreamWorker:
    def __init__(self, camera_id: str, runtime: dict, detector: SittingDetector,
                 camera_client: CameraServiceClient) -> None:
        self.camera_id = camera_id
        self.runtime = runtime
        self.detector = detector
        self.camera_client = camera_client
        self.stop_event = threading.Event()
        self.buffer = FrameBuffer()
        self.preview_jpeg: bytes | None = None
        self.preview_lock = threading.Lock()
        self.connected = False
        self.thread = threading.Thread(target=self.run, name=f"camera-{camera_id}", daemon=True)
        self.status = StatusReporter(self.update_status)
        # Kept across reconnects, so a short network drop does not repeat an alert.
        self.tracker = PersonTracker(settings.track_new_confidence, VISIBLE_CONFIDENCE)
        self.episodes: dict[str, SittingEpisodes] = {}
        self.anchors: dict[int, Point] = {}
        self.grabber: FrameGrabber | None = None
        self.received_before = 0
        self.analyzed = 0
        self.connections = 0
        self.step_ms: dict[str, float] = {}

    def start(self) -> None:
        self.status.start()
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=8)
        self.status.close()

    def latest_preview(self) -> bytes | None:
        with self.preview_lock:
            annotated = self.preview_jpeg
        return annotated if annotated is not None else self.buffer.latest()

    def counters(self) -> dict:
        """`framesDropped` includes frames skipped on purpose to hold the target FPS."""
        grabber = self.grabber
        received = self.received_before + (grabber.received if grabber else 0)
        return {"framesReceived": received, "framesAnalyzed": self.analyzed,
                "framesDropped": max(0, received - self.analyzed),
                "reconnects": max(0, self.connections - 1), "stepMs": dict(self.step_ms)}

    def update_status(self, fps: float, p50: float, p95: float, active: bool) -> None:
        worker_id = f"sitting-{os.getenv('HOSTNAME', 'worker')}" if active else None
        try:
            self.camera_client.update_status(self.camera_id, {
                "fps": round(fps, 1), "p50Ms": round(p50, 1), "p95Ms": round(p95, 1),
                "workerId": worker_id, "isActive": active,
            })
        except httpx.HTTPError:
            LOG.warning("Cannot update camera status for %s", self.camera_id)

    def run(self) -> None:
        fps = target_fps(self.runtime)
        interval = 1 / fps
        stream_url = self.runtime["rtspUrl"]
        scenarios = active_sitting_scenarios(self.runtime)
        while not self.stop_event.is_set():
            capture = cv2.VideoCapture(stream_url, cv2.CAP_FFMPEG,
                                       [cv2.CAP_PROP_N_THREADS, DECODER_THREADS])
            if not capture.isOpened():
                self.connected = False
                LOG.warning("RTSP camera %s unavailable; retrying", self.camera_id)
                self.status.push(0, 0, 0, False)
                capture.release()
                self.stop_event.wait(2)
                continue
            self._consume(capture, interval, scenarios)
            self.stop_event.wait(2)

    def _consume(self, capture: cv2.VideoCapture, interval: float, scenarios: list[dict]) -> None:
        durations: deque[float] = deque(maxlen=100)
        processed = 0
        window_started = next_turn = time.monotonic()
        grabber = self.grabber = FrameGrabber(capture, self.buffer, interval)
        self.connections += 1
        grabber.start()
        try:
            while not self.stop_event.wait(max(0.0, next_turn - time.monotonic())):
                frame = grabber.next_frame(timeout=1)
                if frame is None:
                    if grabber.closed:
                        break
                    continue
                self.connected = True
                now = time.monotonic()
                next_turn = max(next_turn + interval, now)
                if scenarios:
                    self._analyze(frame, scenarios)
                    durations.append((time.monotonic() - now) * 1000)
                self.analyzed += 1
                processed += 1
                if now - window_started >= 5:
                    measured_fps = processed / (now - window_started)
                    p50, p95 = np.percentile(durations, (50, 95)) if durations else (0, 0)
                    self.status.push(measured_fps, float(p50), float(p95), True)
                    window_started = now
                    processed = 0
        except Exception:
            LOG.exception("Camera worker %s failed; reconnecting", self.camera_id)
        finally:
            self.connected = False
            grabber.stop()
            self.received_before += grabber.received
            self.grabber = None
            self.status.push(0, 0, 0, False)

    def _analyze(self, frame: Frame, scenarios: list[dict]) -> None:
        started = time.perf_counter()
        detections = self.detector.infer(frame.image, min_confidence=settings.track_keep_confidence)
        inferred = time.perf_counter()
        track_ids = self.tracker.update([(item.bbox, item.confidence) for item in detections], frame.read_at)
        self._process_scenarios(frame, detections, track_ids, scenarios)
        judged = time.perf_counter()
        self._update_preview(
            frame.image, [item for item in detections if item.confidence >= VISIBLE_CONFIDENCE], scenarios)
        self.step_ms = {name: round(seconds * 1000, 1) for name, seconds in (
            ("inference", inferred - started), ("rules", judged - inferred),
            ("preview", time.perf_counter() - judged))}

    def _process_scenarios(self, frame: Frame, detections: list[PoseDetection],
                           track_ids: list[int | None], scenarios: list[dict]) -> None:
        for scenario in scenarios:
            episodes = self.episodes.setdefault(scenario["id"], SittingEpisodes(
                settings.sitting_confirm_seconds, repeat_seconds=settings.sitting_repeat_seconds))
            polygon = [tuple(point) for point in scenario["zonePolygon"]]
            reports = episodes.update([Observation(
                track_id, item.bbox,
                item.posture if item.confidence >= VISIBLE_CONFIDENCE else "UNKNOWN",
                point_in_polygon(item.anchor, polygon),
            ) for item, track_id in zip(detections, track_ids)], frame.read_at)
            for report in reports:
                detected = detections[track_ids.index(report.track_id)]
                previous = self.anchors.get(report.track_id, detected.anchor)
                try:
                    publish_episode(
                        frame.image, detected, report, camera_id=self.camera_id,
                        zone_id=scenario["zoneId"], behavior_version=scenario["behaviorVersion"],
                        read_at=frame.read_at, motion_px=round(math.dist(detected.anchor, previous), 1))
                except Exception:
                    # Disk or Redis trouble: keep watching and try this report again shortly.
                    LOG.exception("Cannot report sitting on camera %s; will retry", self.camera_id)
                    episodes.mark_failed(report.episode_id, frame.read_at)
                else:
                    episodes.mark_reported(report.episode_id, frame.read_at)
        self.anchors = {track_id: item.anchor for item, track_id in zip(detections, track_ids)
                        if track_id is not None}

    def _update_preview(self, image: np.ndarray, detections: list[PoseDetection],
                        scenarios: list[dict]) -> None:
        annotated = annotate_preview(
            image, detections,
            [[tuple(point) for point in scenario["zonePolygon"]] for scenario in scenarios])
        encoded, preview = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if encoded:
            with self.preview_lock:
                self.preview_jpeg = preview.tobytes()
