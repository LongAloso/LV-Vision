"""Tell people when a camera is lost: without it nobody is watching, and nothing else would say so.

The detector is asked, not camera-service, which records a lost camera and one switched off by somebody alike.
"""

import logging
import os
import threading
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.delivery import Notice, clock, queue
from app.store import CameraWatch, engine, now_utc

LOG = logging.getLogger(__name__)
LOST_AFTER = timedelta(seconds=float(os.getenv("CAMERA_LOST_SECONDS", "300")))
BACK_AFTER = min(timedelta(minutes=1), LOST_AFTER / 5)
EVERY_SECONDS = min(30, LOST_AFTER.total_seconds() / 10)


def titled(name: str) -> str:
    return name if name.lower().startswith("camera") else f"Camera {name}"


def observe(db: Session, now: datetime, cameras: dict[str, bool] | None, names: dict[str, str]) -> None:
    """`cameras`: which of the cameras that should be watched are connected; None when the detector is silent."""
    rows = {row.camera_id: row for row in db.scalars(select(CameraWatch))}
    if cameras is not None:
        for camera_id in rows.keys() - cameras.keys():  # switched off or deleted by somebody
            db.delete(rows.pop(camera_id))
        for camera_id in cameras.keys() - rows.keys():
            rows[camera_id] = CameraWatch(camera_id=camera_id, name=camera_id, told=False)
            db.add(rows[camera_id])
    for camera_id, row in rows.items():
        row.name = names.get(camera_id, row.name)
        if cameras is not None and cameras[camera_id]:
            row.back_since = row.back_since or now
            if row.lost_since and now - row.back_since >= BACK_AFTER:
                if row.told:
                    minutes = round((row.back_since - row.lost_since).total_seconds() / 60)
                    queue(db, Notice(f"camera:{camera_id}:back:{row.back_since.isoformat()}", "CRITICAL",
                                     f"🟢 {titled(row.name)} đã kết nối lại lúc {clock(row.back_since)}, sau {minutes} phút.", now), now)
                row.lost_since, row.told = None, False
            continue
        row.back_since = None
        row.lost_since = row.lost_since or now
        if not row.told and now - row.lost_since >= LOST_AFTER:
            # With nobody to tell yet, it stays untold until somebody is added.
            row.told = queue(db, Notice(f"camera:{camera_id}:lost:{row.lost_since.isoformat()}", "CRITICAL",
                                        f"🔴 {titled(row.name)} mất kết nối từ {clock(row.lost_since)}. Lúc này không có giám sát. "
                                        "Hãy kiểm tra dây mạng và nguồn điện của camera.", now), now) > 0


class CameraWatcher:
    def __init__(self, detector: str, camera_service: str, key: str):
        self.detector, self.camera_service, self.key = detector.rstrip("/"), camera_service.rstrip("/"), key
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="camera-watch", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=4)

    def ask(self, address: str) -> list[dict] | None:
        try:
            with httpx.Client(timeout=5) as client:
                response = client.get(address, headers={"X-Internal-Key": self.key})
                response.raise_for_status()
                return response.json()["items"]
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return None

    def look(self) -> None:
        streams = self.ask(f"{self.detector}/streams")
        cameras = None if streams is None else {row["cameraId"]: bool(row["running"] and row["connected"]) for row in streams}
        named = self.ask(f"{self.camera_service}/api/cameras/internal/status") or []
        with Session(engine) as db:
            observe(db, now_utc(), cameras, {row["id"]: row["name"] for row in named})
            db.commit()

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.look()
            except Exception:
                LOG.exception("Watching the cameras failed; retrying")
            self.stop_event.wait(EVERY_SECONDS)
