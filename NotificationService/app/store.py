"""Durable notification inbox; read state is per Identity user."""

import os
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Notification(Base):
    __tablename__ = "items"
    __table_args__ = {"schema": "notification"}

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    alert_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class ReadReceipt(Base):
    __tablename__ = "read_receipts"
    __table_args__ = {"schema": "notification"}

    notification_id: Mapped[str] = mapped_column(ForeignKey("notification.items.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class Recipient(Base):
    """A phone that proved itself with the code from the web (pairing.py)."""
    __tablename__ = "recipients"
    __table_args__ = {"schema": "notification"}

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    chat_id: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    min_severity: Mapped[str] = mapped_column(String(20), default="CRITICAL", nullable=False)
    with_photo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    problem: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class Delivery(Base):
    """One message to one phone: WAITING, then SENT, FAILED, CANCELLED, or MERGED into the next one."""
    __tablename__ = "deliveries"
    __table_args__ = (UniqueConstraint("recipient_id", "source", "kind", name="uq_delivery_once"),
                      Index("ix_delivery_waiting", "status", "next_try_at"), {"schema": "notification"})

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient_id: Mapped[str | None] = mapped_column(ForeignKey("notification.recipients.id", ondelete="SET NULL"))
    source: Mapped[str | None] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="WAITING", nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(String(2000), nullable=False)
    photo: Mapped[str | None] = mapped_column(String(2048))
    group_key: Mapped[str | None] = mapped_column(String(200))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    next_try_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(String(300))


class CameraWatch(Base):
    """What people were told about a camera (camera_watch.py); kept so that a restart does not repeat it."""
    __tablename__ = "camera_watch"
    __table_args__ = {"schema": "notification"}

    camera_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    lost_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    back_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    told: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


def initialize() -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE SCHEMA IF NOT EXISTS notification"))
    Base.metadata.create_all(engine)


def as_json(row: Notification, read: bool = False) -> dict:
    return {"id": row.id, "alertId": row.alert_id, "severity": row.severity,
            "title": row.title, "createdAt": row.created_at.isoformat(), "isRead": read}


def get_session():
    with Session(engine) as session:
        yield session
