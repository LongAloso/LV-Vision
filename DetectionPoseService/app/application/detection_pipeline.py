from dataclasses import replace
from datetime import datetime, timedelta, timezone

import numpy as np

from app.api.schemas import DetectionResult
from app.domain.events import BehaviorDetected
from app.domain.episode import EpisodeReport
from app.domain.rules import SITTING, Rule
from app.domain.zone import point_in_polygon
from app.inference.detector import PoseDetection
from app.infrastructure.evidence_store import save_snapshot
from app.infrastructure.redis_publisher import publish_behavior


VIETNAM = timezone(timedelta(hours=7))


def process_detections(frame: np.ndarray, detections: list[PoseDetection], *,
                       camera_id: str, zone_id: str, polygon: list[tuple[float, float]],
                       behavior_version: str = "v1", publish: bool = False) -> list[DetectionResult]:
    """Judge a single image: there is no history, so every sitting person in the zone counts."""
    results: list[DetectionResult] = []
    captured_at = datetime.now(VIETNAM)
    for original in detections:
        detected = replace(original, in_zone=point_in_polygon(original.anchor, polygon), zone_id=zone_id)
        active = detected.posture == "SITTING" and detected.in_zone
        metrics = {"torsoAngleDeg": detected.torso_angle_deg,
                   "hipKneeAngleDeg": detected.hip_knee_angle_deg, "motionPx": 0}
        snapshot_url = save_snapshot(frame, detected, captured_at, SITTING) if active else None
        results.append(DetectionResult(
            behaviorCode="PERSON_SITTING" if detected.posture == "SITTING" else "OTHER",
            posture=detected.posture, confidence=detected.confidence, bbox=detected.bbox,
            skeleton=detected.skeleton, inZone=detected.in_zone, zoneId=zone_id,
            metrics=metrics, snapshotUrl=snapshot_url))
        if active and publish:
            _publish(SITTING, detected, camera_id, behavior_version, snapshot_url, captured_at, metrics)
    return results


def publish_episode(rule: Rule, frame: np.ndarray, detected: PoseDetection, report: EpisodeReport, *,
                    camera_id: str, zone_id: str, behavior_version: str,
                    read_at: float, motion_px: float) -> None:
    """Send one event for an episode, dated when the frame arrived from the camera."""
    captured_at = datetime.fromtimestamp(read_at, VIETNAM)
    detected = replace(detected, in_zone=True, zone_id=zone_id)
    snapshot_url = save_snapshot(frame, detected, captured_at, rule)
    _publish(rule, detected, camera_id, behavior_version, snapshot_url, captured_at, {
        **rule.measures(detected),
        "motionPx": motion_px, "trackId": report.track_id, "episodeId": report.episode_id,
        "dwellSec": round(report.dwell_seconds, 1), "repeat": report.repeat})


def _publish(rule: Rule, detected: PoseDetection, camera_id: str, behavior_version: str,
             snapshot_url: str, captured_at: datetime, metrics: dict) -> None:
    publish_behavior(BehaviorDetected(
        cameraId=camera_id, behaviorCode=rule.behavior_code, behaviorVersion=behavior_version,
        confidence=detected.confidence, posture=detected.posture, bbox=detected.bbox,
        skeleton=detected.skeleton, zoneId=detected.zone_id, inZone=True,
        snapshotUrl=snapshot_url, detectedAt=captured_at,
        metrics={**metrics, "zoneMode": "ANY", "template": rule.template}))
