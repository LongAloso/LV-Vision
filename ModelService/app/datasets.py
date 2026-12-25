"""Datasets, their pictures and the boxes drawn in them."""

import math
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, TypeAdapter
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import pictures
from app.auth import manager, reader
from app.files import Refused
from app.forms import name_of, read_form
from app.store import (APPROVED, EXAMINING, NEW, RUNNING, UNSURE, Dataset, Job, Picture, Release, ReleasePicture, SourcePart, Training,
                       engine, lock_dataset, now_utc, purpose_key)

router = APIRouter(prefix="/api")
DOUBTFUL = 0.5  # the AI was less sure than this about at least one box
SMALLEST_BOX = 2  # points
MOST_TOGETHER, MOST_TOGETHER_BYTES, MOST_ABOUT_BYTES = 50, 60 * 1024 ** 2, 2 * 1024 ** 2

Text = lambda least, most: Annotated[str, StringConstraints(strip_whitespace=True, min_length=least, max_length=most)]


def all_different(names: list[str]) -> list[str]:
    keys = [purpose_key(name) for name in names]
    if "" in keys or len(set(keys)) < len(keys):
        raise ValueError("Mỗi loại cần một tên riêng, có chữ hoặc số.")
    return names


class DatasetDetails(BaseModel):
    name: Text(2, 80)
    classes: Annotated[list[Text(1, 40)], Field(min_length=1, max_length=20), AfterValidator(all_different)]
    origin: Text(2, 500)
    license: Text(2, 120)


class Box(BaseModel):
    kind: int = Field(ge=0)
    box: tuple[float, float, float, float]
    by: Literal["AI", "PERSON"]
    confidence: float | None = Field(default=None, ge=0, le=1)


class Review(BaseModel):
    revision: int
    state: Literal["NEW", "APPROVED", "UNSURE"]
    boxes: list[Box] = Field(max_length=300)


def the_dataset(db: Session, dataset_id: str) -> Dataset:
    row = db.get(Dataset, dataset_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy bộ ảnh này. Có thể nó đã bị xóa.")
    return row


def the_picture(db: Session, picture_id: str, **options) -> Picture:
    row = db.get(Picture, picture_id, **options)
    if row is None:
        raise HTTPException(404, "Không tìm thấy ảnh này. Có thể nó đã bị xóa.")
    return row


FILTERS = {"all": True, "new": Picture.state == NEW, "approved": Picture.state == APPROVED, "unsure": Picture.state == UNSURE,
           "doubt": (Picture.state == NEW) & (Picture.doubt < DOUBTFUL)}


def counts_of(db: Session, *condition) -> dict[str, dict]:
    columns = [func.count(case((test, 1))) if name != "all" else func.count() for name, test in FILTERS.items()]
    rows = db.execute(select(Picture.dataset_id, func.coalesce(func.sum(Picture.size_bytes), 0),
                             func.count(func.distinct(Picture.source_key)), *columns).where(*condition).group_by(Picture.dataset_id))
    return {row[0]: {"sizeBytes": int(row[1]), "sources": row[2], **dict(zip(FILTERS, row[3:]))} for row in rows}


NOTHING = {"sizeBytes": 0, "sources": 0, **dict.fromkeys(FILTERS, 0)}


def as_json(row: Dataset, counts: dict) -> dict:
    return {"id": row.id, "name": row.name, "classes": row.classes, "origin": row.origin, "license": row.license,
            "createdBy": row.created_by, "createdAt": row.created_at.isoformat(), "counts": counts.get(row.id, NOTHING)}


def picture_json(row: Picture) -> dict:
    return {"id": row.id, "position": row.position, "state": row.state, "source": row.source, "width": row.width,
            "height": row.height, "boxes": row.boxes, "doubt": row.doubt, "revision": row.revision, "reviewedBy": row.reviewed_by,
            "reviewedAt": row.reviewed_at.isoformat() if row.reviewed_at else None}


@router.get("/datasets")
def list_datasets(_: dict = Depends(reader)) -> dict:
    with Session(engine) as db:
        counts = counts_of(db)
        return {"items": [as_json(row, counts) for row in db.scalars(select(Dataset).order_by(Dataset.created_at.desc()))],
                "usedBytes": sum(item["sizeBytes"] for item in counts.values()), "maxBytes": pictures.MAX_TOTAL_BYTES}


@router.post("/datasets", status_code=201)
def add_dataset(details: DatasetDetails, user: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        row = Dataset(id=f"set-{uuid4().hex[:12]}", created_by=name_of(user), **details.model_dump())
        db.add(row)
        db.commit()
        return as_json(row, {})


@router.post("/datasets/{dataset_id}")
def change_dataset(dataset_id: str, details: DatasetDetails, _: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        lock_dataset(db, dataset_id)
        row = the_dataset(db, dataset_id)
        if len(details.classes) < len(row.classes):
            raise HTTPException(409, "Không bỏ bớt loại được, vì có thể đã có khung dùng loại đó. Bạn có thể đổi tên hoặc thêm loại.")
        row.name, row.classes, row.origin, row.license = details.name, details.classes, details.origin, details.license
        db.commit()
        return as_json(row, counts_of(db, Picture.dataset_id == dataset_id))


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, _: dict = Depends(manager)) -> None:
    with Session(engine) as db:
        lock_dataset(db, dataset_id)
        row = the_dataset(db, dataset_id)
        if db.scalar(select(Job.id).where(Job.dataset_id == dataset_id, Job.state == RUNNING)):
            raise HTTPException(409, "AI đang làm việc với bộ ảnh này. Hãy dừng lại trước khi xóa.")
        if db.scalar(select(Training.id).where(Training.dataset_id == dataset_id, Training.open | (Training.state == EXAMINING))):
            raise HTTPException(409, "Đang có lần huấn luyện dùng bộ ảnh này. Hãy dừng hẳn trước khi xóa.")
        db.delete(row)
        db.commit()
        pictures.remove_all(dataset_id)


@router.get("/datasets/{dataset_id}/pictures")
def list_pictures(dataset_id: str, filter: Literal["all", "new", "doubt", "unsure", "approved"] = "all",
                  after: int = 0, before: int | None = None, limit: int = 60, _: dict = Depends(reader)) -> dict:
    """In the order they were added. `before` gives the pictures just before that position instead."""
    with Session(engine) as db:
        the_dataset(db, dataset_id)
        query = select(Picture).where(Picture.dataset_id == dataset_id, FILTERS[filter] if filter != "all" else True)
        query = (query.where(Picture.position > after).order_by(Picture.position) if before is None else
                 query.where(Picture.position < before).order_by(Picture.position.desc()))
        rows = list(db.scalars(query.limit(max(1, min(limit, 200)))))
        return {"items": [picture_json(row) for row in (rows if before is None else reversed(rows))]}


def add(dataset_id: str, source: str, file, user: dict) -> dict:
    key = purpose_key(source)[:120]
    if not key or len(source) > 120:
        raise HTTPException(422, "Ảnh lấy từ đâu: hãy ghi từ 1 đến 120 ký tự, có chữ hoặc số.")
    try:
        with Session(engine) as db:
            the_dataset(db, dataset_id)
            pictures.check_room(int(db.scalar(select(func.coalesce(func.sum(Picture.size_bytes), 0)))))
        with pictures.Arriving(file) as arriving, Session(engine) as db:
            kept = arriving.kept
            lock_dataset(db, dataset_id)
            the_dataset(db, dataset_id)
            if db.scalar(select(Picture.id).where(Picture.dataset_id == dataset_id, Picture.sha256 == kept.sha256)):
                return {"duplicate": True}
            row = Picture(id=f"pic-{uuid4().hex[:16]}", dataset_id=dataset_id, sha256=kept.sha256, source=source, source_key=key,
                          width=kept.width, height=kept.height, size_bytes=kept.size, added_by=name_of(user))
            db.add(row)
            db.flush()
            arriving.move_in(dataset_id)
            db.commit()
            return {"duplicate": False, "picture": picture_json(row)}
    except Refused as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/datasets/{dataset_id}/pictures", status_code=201)
async def add_picture(dataset_id: str, request: Request, user: dict = Depends(manager)) -> dict:
    form, file = await read_form(request, pictures.MAX_PICTURE_BYTES, "Ảnh quá lớn. Mỗi ảnh tối đa 15 MB.")
    try:
        return await run_in_threadpool(add, dataset_id, str(form.get("source", "")).strip(), file.file, user)
    finally:
        await form.close()


class Labelled(BaseModel):
    """One picture out of a dataset that was labelled elsewhere."""
    size: int = Field(gt=0, le=pictures.MAX_PICTURE_BYTES)
    source: Text(1, 120)
    part: Literal["LEARN", "CHECK", "EXAM"] | None = None
    sure: bool  # none of its labels was unreadable
    # Kind, then center and size as shares of the picture. None: nobody has looked at it.
    labels: Annotated[list[tuple[int, float, float, float, float]], Field(max_length=300)] | None


TOGETHER = TypeAdapter(Annotated[list[Labelled], Field(min_length=1, max_length=MOST_TOGETHER)])


def boxes_of(item: Labelled, width: int, height: int, classes: int) -> tuple[list[dict], bool]:
    """In points, and whether all of them made sense."""
    boxes, fine = [], item.sure
    for kind, x, y, wide, high in item.labels or []:
        corners = ((x - wide / 2) * width, (y - high / 2) * height, (x + wide / 2) * width, (y + high / 2) * height)
        try:
            boxes.append(checked(Box(kind=kind, box=corners, by="PERSON"), width, height, classes))
        except (HTTPException, ValueError):
            fine = False
    return boxes, fine


def add_together(dataset_id: str, file, user: dict) -> dict:
    try:
        items = TOGETHER.validate_json(file.readline(MOST_ABOUT_BYTES))
    except ValueError as exc:
        raise HTTPException(422, "Nhóm ảnh không đúng định dạng.") from exc
    start = file.tell()
    if file.seek(0, 2) - start != sum(item.size for item in items):
        raise HTTPException(422, "Nhóm ảnh không đúng định dạng.")
    file.seek(start)
    if not all(purpose_key(item.source) for item in items):
        raise HTTPException(422, "Có ảnh không ghi lấy từ đâu.")
    try:
        with Session(engine) as db:
            the_dataset(db, dataset_id)
            pictures.check_room(int(db.scalar(select(func.coalesce(func.sum(Picture.size_bytes), 0)))))
        with pictures.ArrivingTogether(file, [item.size for item in items]) as arriving, Session(engine) as db:
            lock_dataset(db, dataset_id)
            classes, by = len(the_dataset(db, dataset_id).classes), name_of(user)
            good = [kept for kept in arriving.kept if isinstance(kept, pictures.Kept)]
            there = set(db.scalars(select(Picture.sha256).where(Picture.dataset_id == dataset_id, Picture.sha256.in_([kept.sha256 for kept in good]))))
            parts = dict(db.execute(select(SourcePart.source_key, SourcePart.part).where(SourcePart.dataset_id == dataset_id)).all())
            answer = {"added": 0, "same": 0, "unsure": 0, "otherPart": 0, "refused": []}
            for number, (item, kept) in enumerate(zip(items, arriving.kept)):
                if isinstance(kept, Refused):
                    answer["refused"].append({"number": number, "reason": str(kept)})
                    continue
                if kept.sha256 in there:
                    answer["same"] += 1
                    continue
                there.add(kept.sha256)
                boxes, fine = boxes_of(item, kept.width, kept.height, classes)
                key = purpose_key(item.source)[:120]
                if item.part and key not in parts:
                    parts[key] = item.part
                    db.add(SourcePart(dataset_id=dataset_id, source_key=key, part=item.part))
                answer["otherPart"] += bool(item.part) and parts[key] != item.part  # what was learned from never becomes an exam
                state = NEW if item.labels is None else APPROVED if fine else UNSURE
                db.add(Picture(id=f"pic-{uuid4().hex[:16]}", dataset_id=dataset_id, sha256=kept.sha256, source=item.source, source_key=key,
                               width=kept.width, height=kept.height, size_bytes=kept.size, added_by=by, state=state, boxes=boxes,
                               reviewed_by=None if state == NEW else by, reviewed_at=None if state == NEW else now_utc()))
                db.flush()  # one by one, as the order in which they are added is the order in which they are shown
                arriving.move_in(number, dataset_id)
                answer["added"] += 1
                answer["unsure"] += state == UNSURE
            db.commit()
            return answer
    except Refused as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/datasets/{dataset_id}/import")
async def import_pictures(dataset_id: str, request: Request, user: dict = Depends(manager)) -> dict:
    """The file: one line of JSON (a list of Labelled), then the pictures one after another. The browser takes a zip apart."""
    form, file = await read_form(request, MOST_TOGETHER_BYTES, "Nhóm ảnh quá lớn.")
    try:
        return await run_in_threadpool(add_together, dataset_id, file.file, user)
    finally:
        await form.close()


@router.get("/pictures/{picture_id}/file")
def picture_file(picture_id: str, small: bool = False, _: dict = Depends(reader)) -> FileResponse:
    with Session(engine) as db:
        row = the_picture(db, picture_id)
        path = pictures.path_of(row.dataset_id, row.sha256, small)
    if not path.is_file():
        raise HTTPException(404, "File của ảnh này bị mất. Hãy xóa ảnh rồi thêm lại.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


def checked(box: Box, width: int, height: int, classes: int) -> dict:
    x1, y1, x2, y2 = box.box
    if not all(map(math.isfinite, box.box)) or box.kind >= classes:
        raise HTTPException(422, "Có khung không hợp lệ.")
    x1, x2, y1, y2 = max(0, x1), min(width, x2), max(0, y1), min(height, y2)
    if x2 - x1 < SMALLEST_BOX or y2 - y1 < SMALLEST_BOX:
        raise HTTPException(422, "Có khung quá nhỏ hoặc nằm ngoài ảnh.")
    return {"kind": box.kind, "box": [round(value, 1) for value in (x1, y1, x2, y2)], "by": box.by,
            "confidence": box.confidence if box.by == "AI" else None}


@router.post("/pictures/{picture_id}")
def review_picture(picture_id: str, review: Review, user: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        row = the_picture(db, picture_id, with_for_update=True)
        if row.revision != review.revision:
            raise HTTPException(409, f"Ảnh này vừa được {row.reviewed_by or 'AI'} sửa. Trang đã lấy lại bản mới nhất, hãy xem lại.")
        classes = len(the_dataset(db, row.dataset_id).classes)
        row.boxes = [checked(box, row.width, row.height, classes) for box in review.boxes]
        row.state, row.doubt, row.revision = review.state, None, row.revision + 1
        row.reviewed_by, row.reviewed_at = name_of(user), now_utc()
        db.commit()
        return picture_json(row)


@router.get("/pictures/{picture_id}")
def one_picture(picture_id: str, _: dict = Depends(reader)) -> dict:
    with Session(engine) as db:
        return picture_json(the_picture(db, picture_id))


@router.delete("/pictures/{picture_id}", status_code=204)
def delete_picture(picture_id: str, _: dict = Depends(manager)) -> None:
    with Session(engine) as db:
        row = the_picture(db, picture_id)
        dataset_id, sha256 = row.dataset_id, row.sha256
        lock_dataset(db, dataset_id)
        db.delete(row)
        db.flush()
        released = db.scalar(select(ReleasePicture.sha256).join(Release, Release.id == ReleasePicture.release_id).where(
            Release.dataset_id == dataset_id, ReleasePicture.sha256 == sha256).limit(1))
        if not released:
            pictures.remove(dataset_id, sha256)
        db.commit()
