"""Work that takes minutes: the AI draws boxes in a dataset (LABEL), a model is examined (EXAM), or the confidence
is chosen from which its boxes count (TUNE, on the check part). One job at a time.

A job is a row in the database, so it goes on after a restart; the thread here only does what the rows say.
"""

import logging
import threading
from contextlib import closing
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import files, pictures
from app.auth import manager, reader
from app.datasets import the_dataset
from app.files import Refused
from app.forms import name_of
from app.scoring import Score, best_confidence
from app.store import (CHECK, DONE, EXAM, FAILED, NEW, RUNNING, STOPPED, Job, ModelVersion, Picture, Release, ReleasePicture, engine,
                       now_utc)

LOG = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
AT_ONCE = 16  # pictures per process: a stop, and somebody trying a model, wait for this many at most
LOOK_AGAIN_SECONDS = 5
LOWEST_CONFIDENCE = 0.05
ENOUGH_TO_TUNE = 400  # pictures
MAX_SOURCES = 50


class Order(BaseModel):
    modelId: str
    mapping: dict[str, Annotated[int, Field(ge=0)]] = Field(min_length=1, max_length=100)
    confidence: float = Field(ge=0.05, le=0.95)


def as_json(job: Job) -> dict:
    return {"id": job.id, "kind": job.kind, "releaseId": job.release_id, "modelId": job.model_id, "modelName": job.model_name,
            "mapping": job.mapping, "confidence": job.confidence, "state": job.state, "total": job.total, "done": job.done,
            "problem": job.problem, "result": job.result, "createdBy": job.created_by, "createdAt": job.created_at.isoformat(),
            "finishedAt": job.finished_at.isoformat() if job.finished_at else None}


def waiting_for(job_id: str, dataset_id: str):
    """Nobody has looked at the picture yet, and this job has not either."""
    return (Picture.dataset_id == dataset_id, Picture.state == NEW, Picture.reviewed_by.is_(None),
            or_(Picture.labelled_by.is_(None), Picture.labelled_by != job_id))


class Worker:
    def __init__(self) -> None:
        self._something_new, self._closing = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None
        self.when_idle = lambda: None  # may add the next job

    def start(self) -> None:
        self._closing.clear()
        self._thread = threading.Thread(target=self._run, name="jobs", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """The job stays marked as running and goes on at the next start."""
        self._closing.set()
        self._something_new.set()
        if self._thread:
            self._thread.join(timeout=20)

    def wake(self) -> None:
        self._something_new.set()

    def _run(self) -> None:
        while not self._closing.is_set():
            self._something_new.clear()
            try:
                with Session(engine) as db:
                    job = db.scalar(select(Job).where(Job.state == RUNNING))
                    db.expunge_all()
                if job:
                    self._do(job)
                    continue
                if self.when_idle():
                    continue
            except Exception:  # the database may be restarting; the row says what to go on with
                LOG.exception("The job could not go on; trying again")
            self._something_new.wait(LOOK_AGAIN_SECONDS)

    def _do(self, job: Job) -> None:
        try:
            with Session(engine) as db:
                model = db.get(ModelVersion, job.model_id)
                if model is None or not files.path_of(model.sha256).is_file():
                    raise Refused("Model này không còn nữa.")
                sha256 = model.sha256
            finished, result = {"LABEL": self._label, "EXAM": self._examine, "TUNE": self._tune}[job.kind](job, sha256)
            if finished:
                self._end(job.id, DONE, result=result)
        except Refused as exc:
            self._end(job.id, FAILED, problem=str(exc))

    @staticmethod
    def _end(job_id: str, state: str, **values) -> None:
        with Session(engine) as db:
            db.execute(update(Job).where(Job.id == job_id, Job.state == RUNNING).values(
                state=state, finished_at=now_utc(), **values))
            db.commit()

    def _may_go_on(self, db: Session, job_id: str, **progress) -> bool:
        """False once somebody stopped the job or the service is closing."""
        going = db.execute(update(Job).where(Job.id == job_id, Job.state == RUNNING).values(**progress)).rowcount
        return bool(going) and not self._closing.is_set()

    @staticmethod
    def _translate(job: Job, answer: dict) -> list[dict]:
        return [{"kind": job.mapping[item["name"]], "box": item["box"], "by": "AI", "confidence": item["confidence"]}
                for item in answer["boxes"] if item["name"] in job.mapping]

    def _label(self, job: Job, sha256: str) -> tuple[bool, None]:
        done = job.done
        while True:
            with Session(engine) as db:
                left = waiting_for(job.id, job.dataset_id)
                rows = db.execute(select(Picture.id, Picture.sha256).where(*left).order_by(Picture.position).limit(AT_ONCE)).all()
                total = done + (db.scalar(select(func.count()).select_from(Picture).where(*left)) or 0)
                going = self._may_go_on(db, job.id, total=total, done=done)
                lost = [row.id for row in rows if not pictures.path_of(job.dataset_id, row.sha256).is_file()]
                if lost:
                    db.execute(update(Picture).where(Picture.id.in_(lost)).values(labelled_by=job.id))
                db.commit()
            if not going or not rows:
                return going, None
            rows = [row for row in rows if row.id not in lost]
            paths = [pictures.path_of(job.dataset_id, row.sha256) for row in rows]
            with closing(files.look_through(sha256, job.confidence, paths)) as answers:
                for row, answer in zip(rows, answers):
                    boxes = self._translate(job, answer)
                    with Session(engine) as db:
                        # Somebody may have opened and saved this picture in the meantime: then theirs stays.
                        drawn = db.execute(update(Picture).where(Picture.id == row.id, *waiting_for(job.id, job.dataset_id)).values(
                            boxes=boxes, doubt=min((box["confidence"] for box in boxes), default=None), labelled_by=job.id,
                            revision=Picture.revision + 1)).rowcount
                        if not self._may_go_on(db, job.id, done=done + drawn):
                            return False, None  # stopped while the model was looking: leave the picture alone
                        db.commit()
                    done += drawn

    def _examine(self, job: Job, sha256: str) -> tuple[bool, dict | None]:
        kinds = sorted(set(job.mapping.values()))
        score, sources = Score(kinds), {}
        for row, found in self._answers(job, sha256, EXAM):
            if found is None:
                return False, None
            score.add(row.boxes, found)
            source = sources.setdefault(row.source, [Score(kinds), 0])
            source[0].add(row.boxes, found)
            source[1] += 1
        lines = [{"name": name, "pictures": count, **its.total()} for name, (its, count) in sources.items()]
        # The worst first; where there was nothing to find, last.
        lines.sort(key=lambda line: (line["foundPercent"] is None, line["foundPercent"] or 0, line["name"]))
        return True, {**score.result(), "sources": lines[:MAX_SOURCES]}

    def _tune(self, job: Job, sha256: str) -> tuple[bool, dict | None]:
        shots = []
        for row, found in self._answers(job, sha256, CHECK, ENOUGH_TO_TUNE):
            if found is None:
                return False, None
            shots.append((row.boxes, found))
        return True, best_confidence(shots, sorted(set(job.mapping.values())))

    def _answers(self, job: Job, sha256: str, part: str, most: int | None = None):
        """Each picture of a part with the boxes the model found, or with None once the job was stopped."""
        with Session(engine) as db:
            rows = db.execute(select(ReleasePicture.sha256, ReleasePicture.boxes, ReleasePicture.source).where(
                ReleasePicture.release_id == job.release_id, ReleasePicture.part == part).order_by(ReleasePicture.sha256)).all()
        rows = rows[:most]  # the order is that of the checksums, so the first ones are a fair choice
        paths = [pictures.path_of(job.dataset_id, row.sha256) for row in rows]
        if not all(path.is_file() for path in paths):
            raise Refused("Có ảnh trong phần thi bị mất file nên không chấm được.")
        done = 0
        for start in range(0, len(rows), AT_ONCE):
            with closing(files.look_through(sha256, job.confidence, paths[start:start + AT_ONCE])) as answers:
                for row, answer in zip(rows[start:start + AT_ONCE], answers):
                    done += 1
                    with Session(engine) as db:
                        going = self._may_go_on(db, job.id, total=len(rows), done=done)
                        db.commit()
                    if not going:
                        yield row, None
                        return
                    yield row, self._translate(job, answer)


worker = Worker()


def new_job(model: ModelVersion, mapping: dict, confidence: float, by: str, **what) -> Job:
    return Job(id=f"job-{uuid4().hex[:12]}", model_id=model.id, model_name=f"{model.purpose_name}, bản {model.version}",
               mapping=mapping, confidence=confidence, created_by=by, **what)


def begin(db: Session, order: Order, classes: list, user: dict, **what) -> dict:
    model = db.get(ModelVersion, order.modelId)
    if model is None:
        raise HTTPException(404, "Không tìm thấy model này. Có thể nó đã bị xóa.")
    if not set(order.mapping) <= set(model.classes) or max(order.mapping.values()) >= len(classes):
        raise HTTPException(422, "Cách ghép loại không khớp với model hoặc bộ ảnh. Hãy mở lại trang và chọn lại.")
    job = new_job(model, order.mapping, order.confidence, name_of(user), **what)
    db.add(job)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "AI đang làm một việc khác. Hãy chờ xong hoặc dừng việc đó trước.") from exc
    worker.wake()
    return as_json(job)


@router.post("/datasets/{dataset_id}/label", status_code=202)
def label(dataset_id: str, order: Order, user: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        dataset = the_dataset(db, dataset_id)
        count = db.scalar(select(func.count()).select_from(Picture).where(*waiting_for("", dataset_id)))
        if not count:
            raise HTTPException(409, "Không còn ảnh nào chưa ai xem để AI khoanh.")
        return begin(db, order, dataset.classes, user, kind="LABEL", dataset_id=dataset_id, total=count)


@router.post("/releases/{release_id}/exams", status_code=202)
def examine(release_id: str, order: Order, user: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        release = db.get(Release, release_id)
        if release is None:
            raise HTTPException(404, "Không tìm thấy bản chốt này.")
        return begin(db, order, release.classes, user, kind="EXAM", dataset_id=release.dataset_id, release_id=release_id,
                     total=release.parts[EXAM]["pictures"])


@router.post("/jobs/{job_id}/stop")
def stop_job(job_id: str, _: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        db.execute(update(Job).where(Job.id == job_id, Job.state == RUNNING).values(state=STOPPED, finished_at=now_utc()))
        db.commit()
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "Không tìm thấy việc này.")
        return as_json(job)


@router.get("/jobs/running")
def running_job(_: dict = Depends(reader)) -> dict:
    with Session(engine) as db:
        job = db.scalar(select(Job).where(Job.state == RUNNING))
        return {"job": {**as_json(job), "datasetId": job.dataset_id} if job else None}
