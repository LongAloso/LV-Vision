"""Orders for the training computer, and the exams of what it has learned.

The training computer (TrainingWorker) keeps no list of its own and cannot reach the database. Every few seconds it says what
it is doing (`turn`) and is told what to do. So it may be switched off at any moment, or stand somewhere else.
"""

import hmac
import os
import tempfile
import time
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import files, jobs, releases
from app.auth import manager, reader
from app.forms import name_of
from app.scoring import UNDECIDED
from app.store import (ACTIVE, CHECK, DONE, EXAM, EXAMINING, FAILED, LEARN, PAUSED, RUNNING, STOPPED, WAITING, Dataset, Job,
                       ModelVersion, Release, Training, engine, now_utc, purpose_key)
from app.versions import NewModel, add

AWAY_SECONDS = 30  # without a word from the training computer
# Pictures per second on the graphics card of the first computer this ran on, until this one has been measured.
FIRST_GUESS = {416: 20.0, 640: 8.5}
ROUND_EXTRA_SECONDS = 15  # every round also starts, checks and saves
_seen: dict = {}  # when the training computer last asked, and its card


def with_key(x_internal_key: str | None = Header(default=None)) -> None:
    key = os.getenv("INTERNAL_API_KEY", "")
    if not key or not x_internal_key or not hmac.compare_digest(key.encode(), x_internal_key.encode()):
        raise HTTPException(403, "Khóa nội bộ không hợp lệ")


router = APIRouter(prefix="/api")
inside = APIRouter(prefix="/internal/trainings", dependencies=[Depends(with_key)])


class Order(BaseModel):
    releaseId: str
    purpose: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    size: Literal[416, 640]
    rounds: int = Field(ge=1, le=300)


class Round(BaseModel):
    round: int
    seconds: float
    score: float


class Turn(BaseModel):
    card: str | None = Field(default=None, max_length=120)
    training: str | None = None  # the one it has in hand
    step: Literal["IDLE", "PREPARING", "LEARNING", "SENDING", "PAUSED", "FAILED"]
    rounds: list[Round] = Field(default=[], max_length=300)
    share: float = Field(default=0, ge=0, le=1)
    speed: float | None = None
    batch: int | None = None
    problem: str | None = Field(default=None, max_length=1000)


def is_on() -> bool:
    return time.monotonic() - _seen.get("at", float("-inf")) < AWAY_SECONDS


def seconds_left(row: Training, learn: int) -> int | None:
    """From the rounds it has done; in the first round, from its speed."""
    if row.rounds:
        each = sum(item["seconds"] for item in row.rounds) / len(row.rounds)
    elif row.speed:
        each = learn / row.speed + ROUND_EXTRA_SECONDS
    else:
        return None
    return max(0, round(each * (row.rounds_wanted - len(row.rounds) - row.share)))


def exam_json(job: Job | None) -> dict | None:
    if job is None or job.state != DONE:
        return None
    return {"modelName": job.model_name, "confidence": job.confidence, **job.result}


def as_json(db: Session, row: Training) -> dict:
    release, dataset = db.get_one(Release, row.release_id), db.get_one(Dataset, row.dataset_id)
    its = {(job.model_id, job.kind): job for job in exams_of(db, row)} if row.model_id else {}
    return {"id": row.id, "datasetId": row.dataset_id, "dataset": dataset.name, "release": release.number, "classes": release.classes,
            "pictures": release.parts[LEARN]["pictures"], "purpose": row.purpose_name, "size": row.size, "roundsWanted": row.rounds_wanted,
            "state": row.state, "pausing": row.pausing, "step": row.step, "rounds": row.rounds, "share": row.share, "speed": row.speed,
            "batch": row.batch, "problem": row.problem, "modelId": row.model_id, "createdBy": row.created_by,
            "createdAt": row.created_at.isoformat(), "finishedAt": row.finished_at.isoformat() if row.finished_at else None,
            "secondsLeft": seconds_left(row, release.parts[LEARN]["pictures"]) if row.state == RUNNING else None,
            "exam": exam_json(its.get((row.model_id, "EXAM"))), "before": exam_json(its.get((row.compared_id, "EXAM")))}


def the_training(db: Session, training_id: str) -> Training:
    row = db.get(Training, training_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Không tìm thấy lần huấn luyện này.")
    return row


def end(row: Training, state: str, problem: str | None = None) -> None:
    row.state, row.problem, row.open, row.pausing, row.finished_at = state, problem, None, False, now_utc()


# ---------- For people ----------

@router.get("/trainings")
def list_trainings(_: dict = Depends(reader)) -> dict:
    with Session(engine) as db:
        rows = list(db.scalars(select(Training).order_by(Training.created_at.desc()).limit(50)))
        speeds = dict(FIRST_GUESS)
        for row in reversed(rows):
            speeds[row.size] = row.speed or speeds[row.size]
        return {"items": [as_json(db, row) for row in rows], "worker": {"on": is_on(), "card": _seen.get("card") if is_on() else None},
                "speeds": speeds, "roundExtraSeconds": ROUND_EXTRA_SECONDS}


@router.post("/trainings", status_code=201)
def start(order: Order, user: dict = Depends(manager)) -> dict:
    if not purpose_key(order.purpose):
        raise HTTPException(422, "Dùng để nhận ra: hãy ghi bằng chữ hoặc số.")
    with Session(engine) as db:
        release = db.get(Release, order.releaseId)
        if release is None:
            raise HTTPException(404, "Không tìm thấy bản chốt này.")
        for part, name in ((LEARN, "Phần học"), (CHECK, "Phần chỉnh")):
            if not sum(release.parts[part]["boxes"]):
                raise HTTPException(409, f"{name} của bản này chưa có khung nào nên không huấn luyện được. "
                                         "Hãy duyệt thêm ảnh có đồ vật rồi chốt bản mới.")
        row = Training(id=f"training-{uuid4().hex[:12]}", dataset_id=release.dataset_id, release_id=release.id,
                       purpose_name=" ".join(order.purpose.split()), size=order.size, rounds_wanted=order.rounds, created_by=name_of(user))
        db.add(row)
        try:
            db.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "Đang có một lần huấn luyện khác chưa xong. Hãy chờ xong hoặc dừng hẳn lần đó trước.") from exc
        return as_json(db, row)


@router.post("/trainings/{training_id}/{action}")
def steer(training_id: str, action: Literal["pause", "resume", "stop"], _: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        row = the_training(db, training_id)
        if action == "pause" and row.state in (WAITING, RUNNING):
            if row.state == RUNNING and is_on():
                row.pausing = True
            else:
                row.state = PAUSED
        elif action == "resume" and (row.state == PAUSED or row.pausing):
            row.state, row.pausing = (RUNNING if row.pausing else WAITING), False
        elif action == "stop" and row.open:
            end(row, STOPPED)
        elif action == "stop" and row.state == EXAMINING:
            db.execute(update(Job).where(Job.id.in_([job.id for job in exams_of(db, row)]), Job.state == RUNNING).values(
                state=STOPPED, finished_at=now_utc()))
            end(row, DONE, "Chưa chấm điểm, vì đã dừng giữa chừng.")
        else:
            raise HTTPException(409, "Lần huấn luyện này vừa đổi trạng thái. Trang đã lấy lại thông tin mới nhất, hãy xem lại.")
        db.commit()
        return as_json(db, row)


# ---------- For the training computer ----------

@inside.post("/turn")
def turn(now: Turn) -> dict:
    _seen.update(at=time.monotonic(), card=now.card)
    with Session(engine) as db:
        row = db.scalar(select(Training).where(Training.open).with_for_update())
        do, work = "WAIT", None
        if now.training:
            if row is None or row.id != now.training:
                do = "DROP"
            else:
                do = note(row, now)
        elif row and row.state in (WAITING, RUNNING) and now.card:  # RUNNING: it was started again and has forgotten
            row.state, row.share, row.step = RUNNING, 0, "PREPARING"
            release = db.get_one(Release, row.release_id)
            do, work = "WORK", {"id": row.id, "classes": release.classes, "size": row.size, "rounds": row.rounds_wanted}
        db.commit()
        hold = db.scalar(select(Job.id).where(Job.state == RUNNING)) is not None
        # Whatever else lies in its folder may go.
        return {"do": do, "work": work, "hold": hold, "keep": [row.id] if row and row.open else []}


def note(row: Training, now: Turn) -> str:
    row.step, row.share, row.speed, row.batch = now.step, now.share, now.speed or row.speed, now.batch or row.batch
    row.rounds = [item.model_dump() for item in now.rounds] or row.rounds
    if now.step == "FAILED":
        end(row, FAILED, now.problem or "Huấn luyện bị lỗi, không rõ lý do.")
        return "DROP"
    if now.step == "PAUSED":
        if row.state == RUNNING and row.pausing:
            row.state, row.pausing = PAUSED, False
        return "WAIT"
    if row.state == PAUSED:  # it was out of reach when somebody paused
        return "PAUSE"
    row.state = RUNNING
    return "PAUSE" if row.pausing else "WORK"


@inside.get("/{training_id}/pictures")
def pictures_to_learn(training_id: str) -> StreamingResponse:
    with Session(engine) as db:
        release = db.get_one(Release, the_training(db, training_id).release_id)
    return StreamingResponse(releases.packed_to_learn(release), media_type="application/zip")


@inside.post("/{training_id}/model")
async def receive_model(training_id: str, request: Request) -> dict:
    with tempfile.TemporaryFile() as file:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > files.MAX_MODEL_BYTES:
                raise HTTPException(413, "Model quá lớn.")
            file.write(chunk)
        file.seek(0)
        return await run_in_threadpool(take_in, training_id, file)


def take_in(training_id: str, file) -> dict:
    with Session(engine) as db:
        row = the_training(db, training_id)
        if row.model_id:  # sent twice, because the first answer got lost
            return {"modelId": row.model_id}
        if row.state != RUNNING:
            raise HTTPException(409, "Lần huấn luyện này đã dừng.")
        release, dataset = db.get_one(Release, row.release_id), db.get_one(Dataset, row.dataset_id)
        details = NewModel(purpose=row.purpose_name, learnedFrom=f"{dataset.name}, bản chốt {release.number}",
                           license=f"AGPL-3.0 (YOLO11s). Ảnh: {dataset.license}"[:120],
                           note=f"Huấn luyện trong hệ thống: {len(row.rounds)} vòng, cỡ ảnh {row.size}.")
        made = add(details, file, {"userId": row.created_by}, release.classes)
        active = db.scalar(select(ModelVersion.id).where(ModelVersion.purpose == purpose_key(row.purpose_name), ModelVersion.state == ACTIVE))
        end(row, EXAMINING)
        row.model_id, row.compared_id, row.learned_at, row.finished_at = made["id"], active, now_utc(), None
        db.commit()
    jobs.worker.wake()
    return {"modelId": made["id"]}


# ---------- The exams ----------

def exams_of(db: Session, row: Training) -> list[Job]:
    """Of the new version and of the one in use then, both on the same pictures. The latest of each kind comes last."""
    when = [Job.created_at >= row.learned_at] + ([Job.created_at <= row.finished_at] if row.finished_at else [])
    return list(db.scalars(select(Job).where(Job.release_id == row.release_id, Job.model_id.in_([row.model_id, row.compared_id]),
                                             Job.kind.in_(["TUNE", "EXAM"]), *when).order_by(Job.created_at)))


def next_exam() -> bool:
    """Called when no job is running. True if it did something."""
    with Session(engine) as db:
        row = db.scalar(select(Training).where(Training.state == EXAMINING).order_by(Training.learned_at).limit(1).with_for_update())
        if row is None:
            return False
        done = {(job.model_id, job.kind): job for job in exams_of(db, row)}
        broken = next((job for job in done.values() if job.state != DONE), None)
        release, order = db.get_one(Release, row.release_id), None
        for model_id in filter(None, (row.model_id, row.compared_id)):
            model = db.get(ModelVersion, model_id)
            kinds = {purpose_key(name): kind for kind, name in enumerate(release.classes)}
            mapping = {name: kinds[purpose_key(name)] for name in (model.classes if model else []) if purpose_key(name) in kinds}
            if not mapping:  # deleted meanwhile, or the version in use knows other things
                continue
            if (model_id, "TUNE") not in done:
                order = "TUNE", model, mapping, jobs.LOWEST_CONFIDENCE, CHECK
            elif (model_id, "EXAM") not in done:
                order = "EXAM", model, mapping, (done[model_id, "TUNE"].result or {}).get("confidence", UNDECIDED), EXAM
            if order:
                break
        if broken or order is None:
            end(row, DONE, f"Chưa chấm xong điểm. {broken.problem or 'Việc chấm đã bị dừng.'}" if broken else None)
            db.commit()
            return True
        kind, model, mapping, confidence, part = order
        db.add(jobs.new_job(model, mapping, confidence, row.created_by, kind=kind, dataset_id=row.dataset_id, release_id=row.release_id,
                            total=release.parts[part]["pictures"]))
        try:
            db.commit()
        except IntegrityError:  # somebody was quicker with a job of their own: afterwards
            return False
        return True
