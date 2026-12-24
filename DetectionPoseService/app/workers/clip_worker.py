import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.infrastructure.clip_encoder import encode_clip
from app.infrastructure.evidence_store import ROOT
from app.infrastructure.redis_publisher import redis_client
from app.streaming.manager import StreamManager


LOG = logging.getLogger(__name__)
STREAM = "vision:clip:jobs"
CURSOR_KEY = "detection-pose:clip:last_id"
OLD_CURSOR_KEY = "detection-sitting:clip:last_id"  # the service had this name until December 2026


class ClipWorker:
    """Answers every clip request once, with a null URL when no clip can be made.

    The answer and the position in the stream are stored in one transaction. Requests that
    arrive while the service is down are still answered, and an answered request is never
    repeated: a second, empty answer would erase the clip already attached to the alert.
    """

    def __init__(self, streams: StreamManager, redis=redis_client) -> None:
        self.streams = streams
        self.redis = redis
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="clip-worker", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=4)

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                for _, messages in self.redis.xread({STREAM: self._cursor()}, count=10, block=1000):
                    for message_id, fields in messages:
                        if not self._handle(message_id, fields):
                            return
            except Exception:
                LOG.exception("Clip worker failed; retrying")
                self.stop_event.wait(2)

    def _cursor(self) -> str:
        cursor = self.redis.get(CURSOR_KEY)
        if cursor is None and self.redis.exists(OLD_CURSOR_KEY):
            self.redis.renamenx(OLD_CURSOR_KEY, CURSOR_KEY)
            cursor = self.redis.get(CURSOR_KEY)
        if cursor is None:
            # First run ever: skip history. A fixed ID, unlike "$", cannot miss jobs between reads.
            newest = self.redis.xrevrange(STREAM, count=1)
            cursor = newest[0][0] if newest else "0-0"
            self.redis.set(CURSOR_KEY, cursor)
        return cursor

    def _handle(self, message_id: str, fields: dict) -> bool:
        """Return False when interrupted by a shutdown; the job is read again after restart."""
        try:
            job = json.loads(fields["payload"])
            alert_id = job["alertId"] if job.get("event") == "lv.clip.requested" else None
        except (AttributeError, KeyError, TypeError, ValueError):
            LOG.exception("Malformed clip job; skipping")
            alert_id = None
        if alert_id is None:
            self.redis.set(CURSOR_KEY, message_id)
            return True
        try:
            clip_url = self.cut(job)
        except Exception:
            LOG.exception("Cannot cut clip for alert %s", alert_id)
            clip_url = None
        if self.stop_event.is_set() and clip_url is None:
            return False
        result = {"event": "lv.clip.done", "alertId": alert_id, "clipUrl": clip_url}
        with self.redis.pipeline(transaction=True) as transaction:
            transaction.xadd(STREAM, {"payload": json.dumps(result)}, maxlen=100_000, approximate=True)
            transaction.set(CURSOR_KEY, message_id)
            transaction.execute()
        return True

    def cut(self, job: dict) -> str | None:
        stream = self.streams.workers.get(job["cameraId"])
        if stream is None:
            return None
        start = datetime.fromisoformat(job["from"]).timestamp()
        end = datetime.fromisoformat(job["to"]).timestamp()
        if end <= start or end - start > 30:
            return None
        if end > time.time() and self.stop_event.wait(min(end - time.time(), 30)):
            return None
        frames = stream.buffer.between(start, end)
        if len(frames) < 2:
            return None
        folder = datetime.fromtimestamp(start, timezone(timedelta(hours=7))).strftime("%Y-%m-%d")
        destination = ROOT / folder
        destination.mkdir(parents=True, exist_ok=True)
        filename = f"clip-{uuid4().hex[:12]}.mp4"
        duration = max(0.001, frames[-1][0] - frames[0][0])
        fps = min(30.0, max(1.0, (len(frames) - 1) / duration))
        encode_clip([image for _, image in frames], fps, destination / filename)
        return f"/detect/pose/evidence/{folder}/{filename}"
