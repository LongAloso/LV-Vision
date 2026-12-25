"""Model versions, and the labelled pictures to teach and examine models with. The files lie on disk."""

import os
import re
import unicodedata
from datetime import datetime, timezone

from sqlalchemy import (JSON, BigInteger, DateTime, Float, ForeignKey, Identity, Index, Integer, String, Text, UniqueConstraint,
                        create_engine, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

WAITING, ACTIVE, RETIRED = "WAITING", "ACTIVE", "RETIRED"
NEW, APPROVED, UNSURE = "NEW", "APPROVED", "UNSURE"  # pictures
LEARN, CHECK, EXAM = "LEARN", "CHECK", "EXAM"  # parts of a dataset
RUNNING, DONE, STOPPED, FAILED = "RUNNING", "DONE", "STOPPED", "FAILED"  # jobs
PAUSED, EXAMINING = "PAUSED", "EXAMINING"  # trainings, next to WAITING and those of the jobs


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


def dataset_key(**options):
    return mapped_column(ForeignKey("model.datasets.id", ondelete="CASCADE"), nullable=False, **options)


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = {"schema": "model"}

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Boxes name their class by its place in this list, so classes are renamed or added at the end, never removed.
    classes: Mapped[list] = mapped_column(JSON, nullable=False)
    origin: Mapped[str] = mapped_column(Text, nullable=False)
    license: Mapped[str] = mapped_column(String(120), nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class Picture(Base):
    """`boxes`: [{"kind": 0, "box": [x1, y1, x2, y2], "by": "AI" | "PERSON", "confidence": 0.4 | null}], in points."""
    __tablename__ = "pictures"
    __table_args__ = (UniqueConstraint("dataset_id", "sha256", name="uq_picture_file"),
                      Index("ix_picture_order", "dataset_id", "position"), {"schema": "model"})

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    dataset_id: Mapped[str] = dataset_key()
    position: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # Pictures of one video, or of one place on one day, look alike: they must not be learned from and examined with.
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    source_key: Mapped[str] = mapped_column(String(120), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(10), default=NEW, nullable=False)
    boxes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    doubt: Mapped[float | None] = mapped_column(Float)  # the least certain box the AI drew, until a person has looked
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    labelled_by: Mapped[str | None] = mapped_column(String(40))  # the job that last drew boxes
    reviewed_by: Mapped[str | None] = mapped_column(String(160))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    added_by: Mapped[str] = mapped_column(String(160), nullable=False)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class SourcePart(Base):
    """Once a source was used for learning or for the exam it stays there, in every later release."""
    __tablename__ = "source_parts"
    __table_args__ = {"schema": "model"}

    dataset_id: Mapped[str] = dataset_key(primary_key=True)
    source_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    part: Mapped[str] = mapped_column(String(10), nullable=False)


class Release(Base):
    """The approved pictures of one moment, divided into parts. Never changed afterwards."""
    __tablename__ = "releases"
    __table_args__ = (UniqueConstraint("dataset_id", "number", name="uq_release"), {"schema": "model"})

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    dataset_id: Mapped[str] = dataset_key()
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    classes: Mapped[list] = mapped_column(JSON, nullable=False)
    parts: Mapped[dict] = mapped_column(JSON, nullable=False)  # pictures, sources and boxes per class of each part
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class ReleasePicture(Base):
    __tablename__ = "release_pictures"
    __table_args__ = {"schema": "model"}

    release_id: Mapped[str] = mapped_column(ForeignKey("model.releases.id", ondelete="CASCADE"), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    part: Mapped[str] = mapped_column(String(10), nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    boxes: Mapped[list] = mapped_column(JSON, nullable=False)


class Job(Base):
    """LABEL draws boxes in a dataset, EXAM measures a model on the exam part of a release. One at a time."""
    __tablename__ = "jobs"
    __table_args__ = (Index("uq_job_running", "state", unique=True, postgresql_where=text(f"state = '{RUNNING}'")),
                      {"schema": "model"})

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    dataset_id: Mapped[str] = dataset_key()
    release_id: Mapped[str | None] = mapped_column(ForeignKey("model.releases.id", ondelete="CASCADE"))
    model_id: Mapped[str] = mapped_column(String(40), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    mapping: Mapped[dict] = mapped_column(JSON, nullable=False)  # name of a class of the model -> class of the dataset
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    state: Mapped[str] = mapped_column(String(10), default=RUNNING, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    problem: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Training(Base):
    """An order for the training computer, then the exams of what came out."""
    __tablename__ = "trainings"
    __table_args__ = {"schema": "model"}

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    dataset_id: Mapped[str] = dataset_key()
    release_id: Mapped[str] = mapped_column(ForeignKey("model.releases.id", ondelete="CASCADE"), nullable=False)
    purpose_name: Mapped[str] = mapped_column(String(80), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)  # points of the side of the picture the model sees
    rounds_wanted: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(10), default=WAITING, nullable=False)
    # True until the training computer is done with it, then empty: the database allows one True.
    open: Mapped[bool | None] = mapped_column(unique=True, default=True)
    pausing: Mapped[bool] = mapped_column(default=False, nullable=False)  # at the end of the round
    step: Mapped[str | None] = mapped_column(String(10))
    rounds: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # [{"round": 1, "seconds": 60, "score": 0.3}]
    share: Mapped[float] = mapped_column(Float, default=0, nullable=False)  # of the round it is in
    speed: Mapped[float | None] = mapped_column(Float)  # pictures per second
    batch: Mapped[int | None] = mapped_column(Integer)
    problem: Mapped[str | None] = mapped_column(Text)
    model_id: Mapped[str | None] = mapped_column(String(40))
    compared_id: Mapped[str | None] = mapped_column(String(40))  # the version that was in use then
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    learned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


def initialize() -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE SCHEMA IF NOT EXISTS model"))
    Base.metadata.create_all(engine)


def lock_purpose(db: Session, purpose: str) -> None:
    """Two people adding or switching at the same moment take turns; ends with the transaction."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"model:{purpose}"})


def lock_dataset(db: Session, dataset_id: str) -> None:
    """Rows and files of one dataset change together."""
    lock_purpose(db, f"dataset:{dataset_id}")
