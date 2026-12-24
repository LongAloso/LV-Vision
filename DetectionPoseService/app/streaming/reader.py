import logging
import math
import os
import threading
import time
from collections import deque
from dataclasses import replace

import cv2
import httpx
import numpy as np

from app.application.detection_pipeline import publish_episode
from app.application.scenario_runtime import active_scenarios, confirm_seconds, on_duty, target_fps, zone_on
from app.core.config import settings
from app.domain.episode import Episodes, Observation
from app.domain.movement import Movement, Movements
from app.domain.rules import RULES
from app.domain.tracker import PersonTracker, iou
from app.domain.zone import Point
from app.inference.detector import VISIBLE_CONFIDENCE, PoseDetection, PoseDetector
from app.infrastructure.camera_client import CameraServiceClient
from app.infrastructure.stream_probe import UNKNOWN, WRONG_CREDENTIALS, camera_problem
from app.streaming.buffer import FrameBuffer
from app.streaming.latest_frame import Frame, FrameGrabber
from app.streaming.preview import annotate_preview
from app.streaming.scene import SceneWatch
from app.streaming.status_reporter import StatusReporter
from app.streaming.view import ViewWatch


LOG = logging.getLogger(__name__)
# FFmpeg holds back one frame per extra decoder thread. OpenCV's default of one per CPU core
# measured 0.68 s behind a 25 fps camera on 16 cores; two threads measured 0.12 s.
DECODER_THREADS = 2
# Weaker boxes than this still keep a person's number, but their posture is a guess.
MOVEMENT_CONFIDENCE = 0.2
# The model often loses someone on the floor. Until they are seen getting up they are still there.
LOST_SECONDS = 10.0
# Someone who came down fast and is gone from view is looked for this long, once per frame. One
# close-up in 160 public clips showed a person lying who was not, so it takes two.
SEARCH_SECONDS = 3.0
MIN_TIMES_FOUND = 2
# Pauses between tries, in seconds; the last one repeats. Cameras lock themselves after a few
# wrong passwords, so a refused password is tried far less often than a missing camera.
RETRY_PAUSES = (2, 5, 10, 15)
REFUSED_PAUSES = (60, 300, 900)


class StreamWorker:
    def __init__(self, camera_id: str, runtime: dict, detector: PoseDetector,
                 camera_client: CameraServiceClient, view: ViewWatch | None = None) -> None:
        self.camera_id = camera_id
        self.runtime = runtime
        self.scenarios = active_scenarios(runtime)
        self.detector = detector
        self.camera_client = camera_client
        self.stop_event = threading.Event()
        self.buffer = FrameBuffer()
        self.preview_jpeg: bytes | None = None
        self.preview_lock = threading.Lock()
        self.connected = False
        self.problem: str | None = None
        self.next_try_at = 0.0
        self.thread = threading.Thread(target=self.run, name=f"camera-{camera_id}", daemon=True)
        self.status = StatusReporter(self.update_status)
        # Kept across reconnects, so a short network drop does not repeat an alert.
        self.tracker = PersonTracker(settings.track_new_confidence, VISIBLE_CONFIDENCE)
        self.movements = Movements()
        self.fallen: dict[int, tuple[PoseDetection, float]] = {}
        # Last clear picture of people who came down fast, when it was, and what searching found.
        self.sinking: dict[int, tuple[PoseDetection, float, list[PoseDetection | None]]] = {}
        self.episodes: dict[str, Episodes] = {}
        self.anchors: dict[int, Point] = {}
        self.grabber: FrameGrabber | None = None
        self.received_before = 0
        self.analyzed = 0
        self.connections = 0
        self.step_ms: dict[str, float] = {}
        self.scene = SceneWatch()
        self.view = view or ViewWatch()

    def start(self) -> None:
        self.status.start()
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=8)
        self.status.close()

    def apply(self, runtime: dict) -> bool:
        """Use new zones from the next frame on. False means the connection itself must change."""
        if runtime.get("rtspUrl") != self.runtime.get("rtspUrl") or target_fps(runtime) != target_fps(self.runtime):
            return False
        self.runtime = runtime
        self.scenarios = active_scenarios(runtime)
        return True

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
                "reconnects": max(0, self.connections - 1), "stepMs": dict(self.step_ms),
                "problem": self.problem, "blind": self.scene.blind, "moved": self.view.moved,
                "retryInSec": max(0, round(self.next_try_at - time.monotonic())) if self.problem else None}

    def update_status(self, fps: float, p50: float, p95: float, active: bool) -> None:
        worker_id = f"pose-{os.getenv('HOSTNAME', 'worker')}" if active else None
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
        tries = 0
        while not self.stop_event.is_set():
            # Ask first: opening a camera that refuses the password would be a second wrong login.
            problem = camera_problem(self.runtime.get("probeUrl") or stream_url)
            if problem is None:
                capture = cv2.VideoCapture(stream_url, cv2.CAP_FFMPEG,
                                           [cv2.CAP_PROP_N_THREADS, DECODER_THREADS])
                if capture.isOpened():
                    self.problem, tries = None, 0
                    self._consume(capture, interval)
                    self._pause(2)
                    continue
                capture.release()
                problem = UNKNOWN
            tries = tries + 1 if problem == self.problem else 1
            pauses = REFUSED_PAUSES if problem == WRONG_CREDENTIALS else RETRY_PAUSES
            pause = pauses[min(tries, len(pauses)) - 1]
            self.connected = False
            self.next_try_at = time.monotonic() + pause
            self.problem = problem
            LOG.warning("RTSP camera %s unavailable (%s); next try in %s s", self.camera_id, problem, pause)
            self.status.push(0, 0, 0, False)
            self._pause(pause)

    def _pause(self, seconds: float) -> None:
        self.stop_event.wait(seconds)

    def _consume(self, capture: cv2.VideoCapture, interval: float) -> None:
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
                self.scene.update(frame.image, frame.read_at)
                self.view.update(frame.image, frame.read_at)
                now = time.monotonic()
                next_turn = max(next_turn + interval, now)
                # self.scenarios may be replaced at any time by apply()
                scenarios = [item for item in self.scenarios if on_duty(item, frame.read_at)]
                if scenarios:
                    self._analyze(frame, scenarios)
                    durations.append((time.monotonic() - now) * 1000)
                elif self.preview_jpeg is not None:
                    self.episodes = {}
                    with self.preview_lock:
                        self.preview_jpeg = None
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
            self.scene.reset()
            self.view.pause()
            grabber.stop()
            self.received_before += grabber.received
            self.grabber = None
            self.status.push(0, 0, 0, False)

    def _analyze(self, frame: Frame, scenarios: list[dict]) -> None:
        started = time.perf_counter()
        detections = self.detector.infer(frame.image, min_confidence=settings.track_keep_confidence)
        inferred = time.perf_counter()
        track_ids = self.tracker.update([(item.bbox, item.confidence) for item in detections], frame.read_at)
        self._keep_memory_of_the_fallen(detections, track_ids)
        detections = [replace(item, movement=self.movements.update(
            track_id, item.posture if item.confidence >= MOVEMENT_CONFIDENCE else "UNKNOWN",
            item.skeleton, item.bbox, frame.read_at)) for item, track_id in zip(detections, track_ids)]
        if any(RULES[scenario["behaviorCode"]].counts_when_lost for scenario in scenarios):
            self._search_for_the_vanished(frame, detections, track_ids)
        lost = self._lost_after_fall(detections, track_ids, frame.read_at)
        self._process_scenarios(frame, detections, track_ids, scenarios, lost)
        judged = time.perf_counter()
        self._update_preview(
            frame.image, [item for item, track_id in zip(detections, track_ids)
                          if item.confidence >= VISIBLE_CONFIDENCE
                          or (track_id and item.confidence >= MOVEMENT_CONFIDENCE
                              and (item.posture == "LYING" or item.movement.fallen))],
            scenarios)
        self.step_ms = {name: round(seconds * 1000, 1) for name, seconds in (
            ("inference", inferred - started), ("rules", judged - inferred),
            ("preview", time.perf_counter() - judged))}

    def _keep_memory_of_the_fallen(self, detections: list[PoseDetection], track_ids: list[int | None]) -> None:
        """The box of someone on the floor jumps in size, so the tracker may take them for someone new."""
        for item, track_id in zip(detections, track_ids):
            if track_id is None or track_id in self.fallen or item.posture != "LYING":
                continue
            old = max((key for key in self.fallen if key not in track_ids),
                      key=lambda key: iou(self.fallen[key][0].bbox, item.bbox), default=None)
            if old is not None and iou(self.fallen[old][0].bbox, item.bbox) > 0:
                self.movements.renumber(old, track_id)
                self.fallen[track_id] = self.fallen.pop(old)

    def _search_for_the_vanished(self, frame: Frame, detections: list[PoseDetection],
                                 track_ids: list[int | None]) -> None:
        """Someone who sits down fast stays in view. If the model sees nobody there any more, look closer."""
        sure = {track_id: item for item, track_id in zip(detections, track_ids)
                if track_id is not None and item.confidence >= MOVEMENT_CONFIDENCE and item.posture != "UNKNOWN"}
        for track_id, item in sure.items():
            self.sinking.pop(track_id, None)
            if item.movement.came_down and not item.movement.fallen:
                self.sinking[track_id] = item, frame.read_at, []
        clear = [item.bbox for item in detections if item.confidence >= VISIBLE_CONFIDENCE]
        self.sinking = {track_id: entry for track_id, entry in self.sinking.items()
                        if track_id in sure or frame.read_at - entry[1] <= SEARCH_SECONDS
                        and not any(iou(entry[0].bbox, box) > 0 for box in clear)}
        track_id = next((key for key in self.sinking if key not in sure), None)
        if track_id is None:
            return
        last, _, looks = self.sinking[track_id]
        # The head may point either way, so the two turns take turns.
        looks.append(self.detector.find_lying(frame.image, last.bbox, clockwise=len(looks) % 2 == 1))
        if looks[-1] and sum(look is not None for look in looks) >= MIN_TIMES_FOUND:
            del self.sinking[track_id]
            self.movements.found_on_the_floor(track_id)
            self.fallen[track_id] = replace(looks[-1], movement=Movement(fallen=True)), frame.read_at

    def _lost_after_fall(self, detections: list[PoseDetection], track_ids: list[int | None],
                         now: float) -> dict[int, PoseDetection]:
        """People last seen down after a fall whom this frame does not show well, by person number."""
        for item, track_id in zip(detections, track_ids):
            if track_id is None or item.confidence < MOVEMENT_CONFIDENCE or item.posture == "UNKNOWN":
                continue
            if item.movement.fallen:
                self.fallen[track_id] = item, now
            else:
                self.fallen.pop(track_id, None)
        clear = [item.bbox for item in detections if item.confidence >= VISIBLE_CONFIDENCE]
        # Someone clearly visible in the same place is that person, up again under a new number.
        self.fallen = {track_id: (item, seen_at) for track_id, (item, seen_at) in self.fallen.items()
                       if now - seen_at <= LOST_SECONDS
                       and (track_id in track_ids or not any(iou(item.bbox, box) > 0 for box in clear))}
        sure = {track_id for item, track_id in zip(detections, track_ids) if item.confidence >= MOVEMENT_CONFIDENCE}
        return {track_id: item for track_id, (item, _) in self.fallen.items() if track_id not in sure}

    def _process_scenarios(self, frame: Frame, seen: list[PoseDetection], seen_ids: list[int | None],
                           scenarios: list[dict], lost: dict[int, PoseDetection]) -> None:
        current = {scenario["id"] for scenario in scenarios}
        self.episodes = {key: value for key, value in self.episodes.items() if key in current}
        for scenario in scenarios:
            rule = RULES[scenario["behaviorCode"]]
            detections, track_ids = seen, seen_ids
            if rule.counts_when_lost and lost:
                kept = [(item, track_id) for item, track_id in zip(seen, seen_ids) if track_id not in lost]
                detections = [*(item for item, _ in kept), *lost.values()]
                track_ids = [*(track_id for _, track_id in kept), *lost]
            episodes = self.episodes.setdefault(scenario["id"], Episodes(
                repeat_seconds=settings.repeat_seconds))
            episodes.confirm_seconds = confirm_seconds(scenario)
            polygon = zone_on(scenario, frame.image.shape[1], frame.image.shape[0])
            reports = episodes.update([Observation(
                track_id, item.bbox,
                rule.judge(item, polygon) if item.confidence >= rule.min_confidence else None,
            ) for item, track_id in zip(detections, track_ids)], frame.read_at)
            for report in reports:
                detected = detections[track_ids.index(report.track_id)]
                previous = self.anchors.get(report.track_id, detected.anchor)
                try:
                    publish_episode(
                        rule, frame.image, detected, report, camera_id=self.camera_id,
                        zone_id=scenario["zoneId"], behavior_version=scenario["behaviorVersion"],
                        read_at=frame.read_at, motion_px=round(math.dist(detected.anchor, previous), 1))
                except Exception:
                    # Disk or Redis trouble: keep watching and try this report again shortly.
                    LOG.exception("Cannot report %s on camera %s; will retry", rule.behavior_code, self.camera_id)
                    episodes.mark_failed(report.episode_id, frame.read_at)
                else:
                    episodes.mark_reported(report.episode_id, frame.read_at)
        self.anchors = {track_id: item.anchor for item, track_id in zip(seen, seen_ids)
                        if track_id is not None}

    def _update_preview(self, image: np.ndarray, detections: list[PoseDetection],
                        scenarios: list[dict]) -> None:
        zones = [(RULES[scenario["behaviorCode"]], zone_on(scenario, image.shape[1], image.shape[0]))
                 for scenario in scenarios]
        flagged = [any(rule.judge(item, polygon) for rule, polygon in zones) for item in detections]
        annotated = annotate_preview(image, detections, flagged, [polygon for _, polygon in zones])
        encoded, preview = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if encoded:
            with self.preview_lock:
                self.preview_jpeg = preview.tobytes()
