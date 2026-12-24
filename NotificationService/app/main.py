"""User inbox and live bell for alerts."""

import asyncio
import os
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth import current_user, internal_key, manage_user
from app.camera_watch import CameraWatcher
from app.delivery import SAMPLE, Notice, Sender, forget_recipient, queue, stop_photos, usage
from app.live import Consumer, hub, redis_client, socket_handler
from app.pairing import Pairing
from app.store import Notification, ReadReceipt, Recipient, as_json, engine, get_session, initialize, now_utc
from app.zalo import ZaloBot, ZaloError

INTERNAL_KEY = os.getenv("INTERNAL_API_KEY", "")
MONTHLY_LIMIT = int(os.getenv("ZALO_MONTHLY_LIMIT") or 3000)
bot = ZaloBot(os.getenv("ZALO_BOT_TOKEN", ""), os.getenv("ZALO_API_URL") or "https://bot-api.zaloplatforms.com")
pairing = Pairing(bot)


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    hub.loop = asyncio.get_running_loop()
    app.state.consumer = Consumer()
    app.state.sender = Sender(bot, gateway=os.getenv("GATEWAY_URL", "http://apigateway:8888"), key=INTERNAL_KEY,
                              monthly_limit=MONTHLY_LIMIT)
    app.state.watcher = CameraWatcher(os.getenv("DETECTOR_URL", "http://detection-pose:8001"),
                                      os.getenv("CAMERA_SERVICE_URL", "http://camera-service:5101"), INTERNAL_KEY)
    for worker in (app.state.consumer, app.state.sender, app.state.watcher):
        worker.start()
    yield
    pairing.cancel()
    for worker in (app.state.consumer, app.state.watcher, app.state.sender):
        worker.stop()
    redis_client.close()
    engine.dispose()


app = FastAPI(title="LV-Vision Notification Service", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    redis_client.ping()
    if not all(worker.thread.is_alive() for worker in (app.state.consumer, app.state.sender, app.state.watcher)):
        raise HTTPException(503, "Notification consumer chưa sẵn sàng")
    return {"status": "OK", "service": "notification-service"}


@app.get("/api/notifications")
def list_notifications(page: int = Query(1, ge=1), page_size: int = Query(10, alias="pageSize", ge=1, le=100),
                       unread_only: bool = Query(False, alias="unreadOnly"),
                       user: dict = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    user_id = user["userId"]
    query = select(Notification, ReadReceipt).outerjoin(
        ReadReceipt, (ReadReceipt.notification_id == Notification.id) & (ReadReceipt.user_id == user_id))
    if unread_only:
        query = query.where(ReadReceipt.notification_id.is_(None))
    rows = db.execute(query.order_by(Notification.created_at.desc(), Notification.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    unread = db.scalar(select(func.count()).select_from(Notification).outerjoin(
        ReadReceipt, (ReadReceipt.notification_id == Notification.id) & (ReadReceipt.user_id == user_id))
                       .where(ReadReceipt.notification_id.is_(None))) or 0
    return {"items": [as_json(row, receipt is not None) for row, receipt in rows],
            "page": page, "pageSize": page_size, "total": total, "unreadCount": unread}


@app.put("/api/notifications/{notification_id}/read")
def mark_read(notification_id: str, user: dict = Depends(current_user),
              db: Session = Depends(get_session)) -> dict:
    row = db.get(Notification, notification_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy thông báo")
    key = (notification_id, user["userId"])
    if db.get(ReadReceipt, key) is None:
        db.add(ReadReceipt(notification_id=notification_id, user_id=user["userId"]))
        db.commit()
    return as_json(row, True)


class PhoneChange(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, str_strip_whitespace=True)

    name: str | None = Field(None, min_length=1, max_length=80)
    min_severity: Literal["WARNING", "CRITICAL"] | None = None
    with_photo: bool | None = None


class PhoneNew(PhoneChange):
    name: str = Field(min_length=1, max_length=80)
    min_severity: Literal["WARNING", "CRITICAL"] = "CRITICAL"
    with_photo: bool = True


def phone_json(row: Recipient) -> dict:
    return {"id": row.id, "name": row.name, "minSeverity": row.min_severity, "withPhoto": row.with_photo,
            "problem": row.problem, "createdAt": row.created_at.isoformat()}


def phone_or_404(db: Session, phone_id: str) -> Recipient:
    row = db.get(Recipient, phone_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy người nhận này")
    return row


@app.get("/api/phones")
def list_phones(_: dict = Depends(manage_user), db: Session = Depends(get_session)) -> dict:
    name, problem, setup = None, bot.problem, not bot.ready
    if bot.ready:
        try:
            name = bot.name()
        except ZaloError as error:
            problem, setup = str(error), error.code == 401
    return {"bot": {"ready": problem is None, "name": name, "problem": problem, "setup": setup},
            "usage": {"sent": usage(db, now_utc()), "limit": MONTHLY_LIMIT},
            "people": [phone_json(row) for row in db.scalars(select(Recipient).order_by(Recipient.created_at, Recipient.id))]}


@app.get("/api/phones/internal/status")
def bot_status(_: None = Depends(internal_key)) -> dict:
    """For system-service: a refused bot cannot say so on the phone. Without a bot nothing is refused."""
    try:
        if bot.ready:
            bot.name()
    except ZaloError as error:
        return {"rejected": not error.away}
    return {"rejected": False}


@app.post("/api/phones/pairing", status_code=201)
def start_pairing(body: PhoneNew, _: dict = Depends(manage_user)) -> dict:
    if not bot.ready:
        raise HTTPException(409, bot.problem)
    return pairing.start(body.name, body.min_severity, body.with_photo)


@app.get("/api/phones/pairing")
def pairing_state(_: dict = Depends(manage_user)) -> dict:
    return pairing.state()


@app.delete("/api/phones/pairing", status_code=204)
def cancel_pairing(_: dict = Depends(manage_user)) -> None:
    pairing.cancel()


@app.patch("/api/phones/{phone_id}")
def change_phone(phone_id: str, body: PhoneChange, _: dict = Depends(manage_user),
                 db: Session = Depends(get_session)) -> dict:
    row = phone_or_404(db, phone_id)
    row.name, row.min_severity = body.name or row.name, body.min_severity or row.min_severity
    if body.with_photo is False:
        stop_photos(db, row)
    elif body.with_photo:
        row.with_photo = True
    db.commit()
    return phone_json(row)


@app.delete("/api/phones/{phone_id}", status_code=204)
def remove_phone(phone_id: str, _: dict = Depends(manage_user), db: Session = Depends(get_session)) -> None:
    forget_recipient(db, phone_or_404(db, phone_id))
    db.commit()


@app.post("/api/phones/{phone_id}/test", status_code=202)
def try_phone(phone_id: str, _: dict = Depends(manage_user), db: Session = Depends(get_session)) -> dict:
    row, now = phone_or_404(db, phone_id), now_utc()
    queue(db, Notice(f"test:{uuid4().hex}", "CRITICAL", "🔔 Tin thử từ LV-Vision. Không có chuyện gì xảy ra.", now, photo=SAMPLE),
          now, only=row)
    db.commit()
    return {"queued": True}


@app.websocket("/ws/notifications")
async def notification_socket(socket: WebSocket) -> None:
    await socket_handler(socket)
