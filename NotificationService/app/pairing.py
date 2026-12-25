"""Adding a phone: the web shows a code, and whoever sends it to the bot from Zalo gets the alerts.

Zalo is only asked for messages while a code is waiting. Anybody can find the bot, so a code is random, works once,
ends after five minutes, and ends early after five wrong ones.
"""

import hmac
import logging
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.delivery import Notice, queue
from app.store import Recipient, engine, now_utc
from app.zalo import ZaloBot, ZaloError

LOG = logging.getLogger(__name__)
LASTS = timedelta(minutes=5)
WRONG_LIMIT = 5
CLOCK_ERROR = timedelta(minutes=1)


class Pairing:
    def __init__(self, bot: ZaloBot, poll_seconds: int = 5):
        self.bot, self.poll_seconds = bot, poll_seconds
        self.lock = threading.Lock()
        self.round = 0  # which code is waiting: an older thread sees that it was replaced
        self.current: dict = {"state": "NONE"}

    def begin(self, name: str, min_severity: str, with_photo: bool, now: datetime) -> str:
        code = f"{secrets.randbelow(1_000_000):06}"
        with self.lock:
            self.round += 1
            self.current = {"state": "WAITING", "code": code, "name": name, "min_severity": min_severity,
                            "with_photo": with_photo, "from": now, "until": now + LASTS, "wrong": 0, "problem": None}
        return code

    def start(self, name: str, min_severity: str, with_photo: bool) -> dict:
        self.begin(name, min_severity, with_photo, now_utc())
        threading.Thread(target=self.listen, args=(self.round,), name="phone-pairing", daemon=True).start()
        return self.state()

    def cancel(self) -> None:
        with self.lock:
            self.round += 1
            self.current = {"state": "NONE"}

    def state(self) -> dict:
        """For the web; the code is only shown while it can still be used."""
        with self.lock:
            self._expire(now_utc())
            found = {key: self.current.get(key) for key in ("state", "name", "problem")}
            if self.current["state"] == "WAITING":
                found |= {"code": self.current["code"], "until": self.current["until"].isoformat()}
            return found

    def _expire(self, now: datetime) -> None:
        if self.current["state"] == "WAITING" and now > self.current["until"]:
            self.current["state"] = "EXPIRED"

    def listen(self, mine: int) -> None:
        pause = threading.Event()
        while self.round == mine and self.state()["state"] == "WAITING":
            problem = None
            try:
                for event in self.bot.updates(self.poll_seconds):
                    self.hear(event, now_utc())
            except ZaloError as error:
                problem = str(error)
            except Exception:
                LOG.exception("Pairing a phone failed; retrying")
                problem = "Có lỗi khi đọc tin từ Zalo."
            with self.lock:
                if self.round == mine:
                    self.current["problem"] = problem
            pause.wait(2 if problem else .2)

    def hear(self, event: dict, now: datetime) -> None:
        """One message somebody wrote to the bot. Most of them mean nothing to us."""
        message = event.get("message") if isinstance(event, dict) else None
        chat = message.get("chat") if isinstance(message, dict) else None
        if not isinstance(chat, dict) or chat.get("chat_type") != "PRIVATE" or not chat.get("id"):
            return
        words = str(message.get("text") or "").strip()
        if not re.fullmatch(r"[0-9]{6}", words):
            return
        with self.lock:
            self._expire(now)
            if self.current["state"] != "WAITING":
                return
            try:
                written = datetime.fromtimestamp(int(message["date"]) / 1000, timezone.utc)
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                return
            if written < self.current["from"] - CLOCK_ERROR:
                return
            if not hmac.compare_digest(words, self.current["code"]):
                self.current["wrong"] += 1
                if self.current["wrong"] >= WRONG_LIMIT:
                    self.current["state"] = "REFUSED"
                return
            self._add(str(chat["id"]), now)
            self.current["state"] = "PAIRED"

    def _add(self, chat_id: str, now: datetime) -> None:
        with Session(engine) as db:
            person = db.scalar(select(Recipient).where(Recipient.chat_id == chat_id))
            if person is None:
                person = Recipient(id=f"phone-{uuid4().hex[:12]}", chat_id=chat_id)
                db.add(person)
            person.name, person.min_severity = self.current["name"], self.current["min_severity"]
            person.with_photo, person.problem = self.current["with_photo"], None
            db.flush()
            queue(db, Notice(f"paired:{uuid4().hex}", "CRITICAL",
                             f"✅ Đã ghép xong. Từ giờ {person.name} nhận cảnh báo của LV Vision ở đây.", now), now, only=person)
            db.commit()
