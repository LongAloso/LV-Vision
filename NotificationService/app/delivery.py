"""Messages to phones: written to the database first, then sent by a thread of its own.

The text goes first and the picture follows as a second message, so a slow or missing picture never delays the
warning. A message that may or may not have arrived is sent again: twice is better than never.
"""

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.store import Delivery, Recipient, engine, now_utc
from app.zalo import ZaloBot, ZaloError

LOG = logging.getLogger(__name__)
VIETNAM = timezone(timedelta(hours=7))
RANK = {"INFO": 0, "WARNING": 1, "CRITICAL": 2}
MARK = {"INFO": "🔵", "WARNING": "🟠", "CRITICAL": "🔴"}
TOO_OLD = timedelta(minutes=60)
PICTURE_TOO_OLD = timedelta(minutes=10)
LATE = timedelta(minutes=2)
QUIET = timedelta(minutes=5)
SLOWEST_RETRY = 60  # seconds
SAMPLE = "sample"
SAMPLE_FILE = Path(__file__).with_name("sample.jpg")


@dataclass(frozen=True)
class Notice:
    source: str  # the alert, or the camera event: one message per person
    severity: str
    text: str
    occurred_at: datetime
    group: str | None = None  # repeats of the same group within QUIET are only counted
    photo: str | None = None


def clock(moment: datetime) -> str:
    return moment.astimezone(VIETNAM).strftime("%H:%M:%S ngày %d/%m")


def alert_notice(payload: dict, seen_at: datetime) -> Notice:
    """Events written before December 2026 only have a title."""
    occurred = datetime.fromisoformat(payload["detectedAt"]) if payload.get("detectedAt") else seen_at
    severity = payload["severity"] if payload["severity"] in RANK else "WARNING"
    what = payload["title"]
    if payload.get("behaviorName") and payload.get("cameraName"):
        camera = payload["cameraName"]
        camera = camera if camera.lower().startswith("camera") else f"camera {camera}"
        what = f"{payload['behaviorName']}. " + ", ".join(filter(None, (payload.get("placeName"), camera)))
    urgent = " Hãy kiểm tra ngay." if severity == "CRITICAL" else ""
    group = f"{payload['cameraId']}:{payload['behaviorCode']}" if payload.get("cameraId") and payload.get("behaviorCode") else None
    return Notice(payload["alertId"], severity, f"{MARK[severity]} {what}, {clock(occurred)}.{urgent}", occurred,
                  group, payload.get("snapshotUrl"))


def queue(db: Session, notice: Notice, now: datetime, only: Recipient | None = None) -> int:
    """Write down one message per person who wants it. The caller commits; what is too old is dropped when sending."""
    people = [only] if only else [row for row in db.scalars(select(Recipient))
                                  if RANK[notice.severity] >= RANK.get(row.min_severity, 2)]
    for person in people:
        row = Delivery(recipient_id=person.id, source=notice.source, kind="TEXT", severity=notice.severity, text=notice.text,
                       photo=notice.photo, group_key=notice.group, occurred_at=notice.occurred_at, next_try_at=now)
        if notice.group:
            mine = (Delivery.recipient_id == person.id, Delivery.kind == "TEXT", Delivery.group_key == notice.group)
            last = db.scalar(select(func.max(Delivery.occurred_at)).where(*mine, Delivery.status.in_(("WAITING", "SENT"))))
            if last and last <= notice.occurred_at < last + QUIET:
                row.status = "MERGED"
            elif last:
                more = db.scalar(select(func.count()).where(*mine, Delivery.status == "MERGED", Delivery.occurred_at >= last))
                row.text += f" Đã có thêm {more} lần từ tin trước." if more else ""
        db.add(row)
    return len(people)


def usage(db: Session, now: datetime) -> int:
    """Messages sent this month; Zalo counts texts and pictures alike."""
    month = now.astimezone(VIETNAM).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(func.count()).where(Delivery.status == "SENT", Delivery.sent_at >= month)) or 0


def _cancel(db: Session, person: Recipient, *more) -> None:
    db.execute(update(Delivery).where(Delivery.recipient_id == person.id, Delivery.status == "WAITING", *more)
               .values(status="CANCELLED"))


def forget_recipient(db: Session, person: Recipient) -> None:
    """What was sent stays, without a name, because it counts for the month."""
    _cancel(db, person)
    db.delete(person)


def stop_photos(db: Session, person: Recipient) -> None:
    person.with_photo = False
    _cancel(db, person, Delivery.kind == "PHOTO")


class Sender:
    def __init__(self, bot: ZaloBot, *, gateway: str, key: str, monthly_limit: int = 3000):
        self.bot, self.gateway, self.key, self.monthly_limit = bot, gateway.rstrip("/"), key, monthly_limit
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="phone-sender", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=4)

    def run(self) -> None:
        while not self.stop_event.is_set():
            wait = 1
            try:
                wait = 1 if self.round(now_utc()) else 5
            except Exception:
                LOG.exception("Phone messages failed; retrying")
                wait = 5
            self.stop_event.wait(wait)

    def round(self, now: datetime) -> bool:
        """Send everything that is due. False: Zalo is away, so wait a little."""
        if not self.bot.ready:
            return True
        while not self.stop_event.is_set():
            with Session(engine, expire_on_commit=False) as db:
                row = db.scalar(select(Delivery).where(Delivery.status == "WAITING", Delivery.next_try_at <= now)
                                .order_by(Delivery.kind.desc(), (Delivery.severity == "CRITICAL").desc(),
                                          Delivery.next_try_at, Delivery.id).limit(1))
                if row is None:
                    return True
                person = db.get(Recipient, row.recipient_id) if row.recipient_id else None
                reason = self._pointless(db, row, person, now)
                if reason:
                    row.status, row.error = "FAILED", row.error or reason
                    db.commit()
                    continue
                db.commit()  # do not hold the database while waiting for Zalo
                try:
                    if row.kind == "TEXT":
                        late = "(Tin gửi muộn) " if now - row.occurred_at > LATE else ""
                        self.bot.send_text(person.chat_id, late + row.text)
                    else:
                        self.bot.send_photo(person.chat_id, self._picture(row.photo))
                except ZaloError as error:
                    row.attempts += 1
                    row.error = str(error)
                    if error.permanent:
                        row.status = "FAILED"
                    row.next_try_at = now + timedelta(seconds=min(5 * 2 ** min(row.attempts, 6), SLOWEST_RETRY))
                    self._note(db, person.id, str(error))
                    db.commit()
                    LOG.warning("Phone message %s (%s) not sent: %s", row.id, row.kind, error)
                    if error.away:
                        return False
                    continue
                row.status, row.sent_at, row.error = "SENT", now, None
                self._note(db, person.id, None)
                if row.kind == "TEXT" and row.photo:
                    self._queue_picture(db, row, now)
                db.commit()
        return True

    def _pointless(self, db: Session, row: Delivery, person: Recipient | None, now: datetime) -> str | None:
        if person is None:
            return "Người nhận đã bị xóa."
        if now - (row.occurred_at if row.kind == "TEXT" else row.created_at) > (TOO_OLD if row.kind == "TEXT" else PICTURE_TOO_OLD):
            return "Quá lâu mới gửi được nên đã bỏ."
        if (row.kind == "PHOTO" or row.severity != "CRITICAL") and usage(db, now) >= self.monthly_limit * .95:
            return "Sắp hết số tin của tháng, để dành cho cảnh báo nghiêm trọng."
        return None

    @staticmethod
    def _note(db: Session, person_id: str, problem: str | None) -> None:
        db.execute(update(Recipient).where(Recipient.id == person_id).values(problem=problem))

    @staticmethod
    def _queue_picture(db: Session, row: Delivery, now: datetime) -> None:
        # Asked again: the person may have been removed or switched pictures off while the text was on its way.
        if db.scalar(select(Recipient.id).where(Recipient.id == row.recipient_id, Recipient.with_photo.is_(True))):
            db.add(Delivery(recipient_id=row.recipient_id, source=row.source, kind="PHOTO", severity=row.severity, text="",
                            photo=row.photo, occurred_at=row.occurred_at, created_at=now, next_try_at=now))

    def _picture(self, path: str) -> bytes:
        if path == SAMPLE:
            return SAMPLE_FILE.read_bytes()
        # The internal key must only ever go to our own gateway.
        if not path.startswith("/detect/") or ".." in path:
            raise ZaloError("Địa chỉ ảnh không đúng.", permanent=True)
        try:
            with httpx.Client(timeout=10) as client:
                response = client.get(self.gateway + path, headers={"X-Internal-Key": self.key})
        except httpx.HTTPError:
            raise ZaloError("Chưa lấy được ảnh.") from None
        if response.status_code == 404:
            raise ZaloError("Ảnh không còn trên máy.", permanent=True)
        if response.status_code != 200:
            raise ZaloError(f"Chưa lấy được ảnh, mã {response.status_code}.")
        return response.content
