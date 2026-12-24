"""Model versions. The files themselves lie in MODEL_DIR, named after their checksum."""

import os
import re
import unicodedata
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, Index, Integer, String, Text, UniqueConstraint, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

WAITING, ACTIVE, RETIRED = "WAITING", "ACTIVE", "RETIRED"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def purpose_key(name: str) -> str:
    """'Điện thoại' and 'điện  thoại' are the same purpose: 'dien-thoai'."""
    plain = unicodedata.normalize("NFD", name.lower().replace("đ", "d"))
    return re.sub(r"[^a-z0-9]+", "-", "".join(char for char in plain if not unicodedata.combining(char))).strip("-")


class Base(DeclarativeBase):
    pass


class ModelVersion(Base):
    __tablename__ = "versions"
    __table_args__ = (
        UniqueConstraint("purpose", "version", name="uq_model_version"),
        UniqueConstraint("purpose", "sha256", name="uq_model_file"),
        Index("uq_model_active", "purpose", unique=True, postgresql_where=text(f"state = '{ACTIVE}'")),
        {"schema": "model"})

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(80), nullable=False)
    purpose_name: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(10), default=WAITING, nullable=False)
    classes: Mapped[list] = mapped_column(JSON, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    learned_from: Mapped[str] = mapped_column(Text, nullable=False)
    license: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # Percent, typed in by the person who examined the model elsewhere; empty when nobody did.
    found_percent: Mapped[float | None] = mapped_column(Float)
    right_percent: Mapped[float | None] = mapped_column(Float)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    used_by: Mapped[str | None] = mapped_column(String(160))
    used_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


def initialize() -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE SCHEMA IF NOT EXISTS model"))
    Base.metadata.create_all(engine)


def lock_purpose(db: Session, purpose: str) -> None:
    """Two people adding or switching at the same moment take turns; ends with the transaction."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"model:{purpose}"})
