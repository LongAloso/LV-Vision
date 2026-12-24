"""Tells a watcher outside the house that this computer lives and still watches.

A computer that is off cannot say so. The watcher (Healthchecks.io) sends an email when it hears nothing for a while,
or when it is told what is broken. Whoever knows the address can pretend that all is well, so it is a secret: it
must never reach a log, an error message or the web.
"""

import logging
import re
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import httpx

LOG = logging.getLogger(__name__)
for _name in ("httpx", "httpcore"):  # both write down the full address of every request
    logging.getLogger(_name).setLevel(logging.CRITICAL)

PARTS = {"detection-pose": "Phát hiện hành vi", "camera-service": "Quản lý camera",
         "alert-service": "Cảnh báo", "notification-service": "Thông báo"}


def broken_parts(ask: Callable[[str], dict | None], redis_answers: Callable[[], bool], addresses: dict[str, str]) -> list[str]:
    """Names of what stops the watching. `ask` returns None when there is no good answer.

    A lost camera is not listed: the phone message about it is still sent."""
    broken = [name for service, name in PARTS.items() if ask(addresses[service]) is None]
    if not redis_answers():
        broken.append("Hàng đợi")
    if (ask(addresses["zalo"]) or {}).get("rejected"):
        broken.append("Bot Zalo bị từ chối")
    return broken


class Outside:
    def __init__(self, address: str, look: Callable[[], list[str]], *, every: float = 120, broken_after: float = 300,
                 pauses: tuple[float, ...] = (2, 5)):
        address = address.strip().rstrip("/")
        self.problem = None if re.fullmatch(r"https?://[\w.:-]+/\S+", address) else \
            "Địa chỉ báo không đúng dạng." if address else "Chưa bật theo dõi từ bên ngoài."
        self.configured = self.problem is None
        self._address, self.look = address, look
        self.every, self.broken_after, self.pauses = every, timedelta(seconds=broken_after), pauses
        self.broken: list[str] = []
        self.broken_since: datetime | None = None
        self.last_round: datetime | None = None
        self.last_sent: datetime | None = None
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="outside-watch", daemon=True)

    def start(self) -> None:
        if self.configured:
            self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread.ident:
            self.thread.join(timeout=4)

    @property
    def healthy(self) -> bool:
        return self.thread.ident is None or self.thread.is_alive()

    def status(self) -> dict:
        return {"configured": self.configured, "problem": self.problem, "broken": self.broken,
                "lastSentAt": self.last_sent.isoformat() if self.last_sent else None}

    def round(self, now: datetime) -> None:
        if not self.configured:
            return
        self.broken = self.look()
        # After the computer slept, everything needs a moment to start: the sleep does not count as being broken.
        slept = self.last_round and now - self.last_round > max(self.broken_after, timedelta(seconds=self.every * 2))
        self.last_round = now
        if not self.broken:
            self.broken_since = None
            self._tell("", "", now)
            return
        if self.broken_since is None or slept:
            self.broken_since = now
        if now - self.broken_since >= self.broken_after:
            self._tell("/fail", "Hỏng: " + ", ".join(self.broken), now)

    def _tell(self, kind: str, text: str, now: datetime) -> None:
        answer = None
        for pause in (*self.pauses, None):
            try:
                with httpx.Client(timeout=10) as client:
                    response = client.post(self._address + kind, content=text.encode())
                answer = response.text.strip() if response.status_code == 200 else None
            except Exception:  # its text or traceback may hold the address
                answer = None
            if answer is not None or pause is None or self.stop_event.wait(pause):
                break
        if answer == "OK":
            self.last_sent, self.problem = now, None
            return
        # An unknown address is also answered with 200, but with other words.
        self.problem = "Không gửi được tín hiệu ra ngoài." if answer is None else \
            "Địa chỉ báo không đúng. Hãy chép lại từ trang của dịch vụ."
        LOG.warning("Watcher outside: %s", self.problem)

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.round(datetime.now(timezone.utc))
            except Exception:
                LOG.exception("Telling the watcher outside failed; retrying")
            self.stop_event.wait(self.every)
