"""Freezing the approved pictures into a release, dividing it into parts, and downloading it."""

import json
import secrets
import threading
import time
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import pictures
from app.auth import manager, reader
from app.datasets import as_json as dataset_json
from app.datasets import counts_of, the_dataset
from app.forms import name_of
from app.jobs import as_json as job_json
from app.store import (APPROVED, CHECK, EXAM, LEARN, Dataset, Job, Picture, Release, ReleasePicture, SourcePart, engine,
                       lock_dataset, purpose_key)

router = APIRouter(prefix="/api")
SHARES = {LEARN: 0.70, CHECK: 0.15, EXAM: 0.15}
FOLDERS = {LEARN: "train", CHECK: "val", EXAM: "test"}  # the names YOLO uses
TICKET_SECONDS = 60
_tickets: dict[str, tuple[str, float]] = {}
_tickets_lock = threading.Lock()


def divide(sizes: dict[str, int], fixed: dict[str, str]) -> dict[str, str]:
    """Part of each source. Sources that have a part keep it; the others, largest first, go where most is missing."""
    parts = {source: fixed[source] for source in sizes if source in fixed}
    have = {part: sum(sizes[source] for source, its in parts.items() if its == part) for part in SHARES}
    whole = sum(sizes.values())
    for source in sorted(set(sizes) - set(parts), key=lambda source: (-sizes[source], source)):
        empty = [part for part in SHARES if not have[part]]
        part = max(empty or SHARES, key=lambda part: SHARES[part] - have[part] / whole)
        parts[source] = part
        have[part] += sizes[source]
    return parts


def release_json(row: Release) -> dict:
    lacking = [{"part": part, "kinds": [kind for kind, count in enumerate(row.parts[part]["boxes"]) if not count]} for part in SHARES]
    return {"id": row.id, "number": row.number, "classes": row.classes, "parts": row.parts, "createdBy": row.created_by,
            "createdAt": row.created_at.isoformat(), "lacking": [item for item in lacking if item["kinds"]]}


@router.post("/datasets/{dataset_id}/releases", status_code=201)
def release(dataset_id: str, user: dict = Depends(manager)) -> dict:
    with Session(engine) as db:
        lock_dataset(db, dataset_id)
        dataset = the_dataset(db, dataset_id)
        by_source: dict[str, list[Picture]] = defaultdict(list)
        for row in db.scalars(select(Picture).where(Picture.dataset_id == dataset_id, Picture.state == APPROVED)):
            by_source[row.source_key].append(row)
        if len(by_source) < len(SHARES):
            raise HTTPException(409, f"Cần ảnh đã duyệt từ ít nhất 3 nguồn khác nhau, hiện có {len(by_source)}. Mỗi nguồn là một video, "
                                     "hoặc ảnh của một nơi trong một ngày.")
        fixed = dict(db.execute(select(SourcePart.source_key, SourcePart.part).where(SourcePart.dataset_id == dataset_id)).all())
        parts = divide({source: len(rows) for source, rows in by_source.items()}, fixed)
        if missing := set(SHARES) - set(parts.values()):
            names = {LEARN: "phần học", CHECK: "phần chỉnh", EXAM: "phần thi"}
            raise HTTPException(409, f"Chưa có ảnh đã duyệt nào cho {' và '.join(names[part] for part in SHARES if part in missing)}. "
                                     "Hãy duyệt thêm ảnh từ một nguồn mới.")
        db.add_all(SourcePart(dataset_id=dataset_id, source_key=source, part=part) for source, part in parts.items() if source not in fixed)
        counts = {part: {"pictures": 0, "sources": 0, "boxes": [0] * len(dataset.classes)} for part in SHARES}
        for source, rows in by_source.items():
            count = counts[parts[source]]
            count["sources"] += 1
            count["pictures"] += len(rows)
            for row in rows:
                for box in row.boxes:
                    count["boxes"][box["kind"]] += 1
        number = (db.scalar(select(func.max(Release.number)).where(Release.dataset_id == dataset_id)) or 0) + 1
        made = Release(id=f"release-{uuid4().hex[:12]}", dataset_id=dataset_id, number=number, classes=dataset.classes, parts=counts,
                       created_by=name_of(user))
        db.add(made)
        db.flush()
        db.add_all(ReleasePicture(release_id=made.id, sha256=row.sha256, part=parts[source], source=row.source, width=row.width,
                                  height=row.height, boxes=row.boxes) for source, rows in by_source.items() for row in rows)
        db.commit()
        return release_json(made)


@router.get("/datasets/{dataset_id}")
def one_dataset(dataset_id: str, _: dict = Depends(reader)) -> dict:
    with Session(engine) as db:
        dataset = the_dataset(db, dataset_id)
        releases = db.scalars(select(Release).where(Release.dataset_id == dataset_id).order_by(Release.number.desc()))
        jobs = list(db.scalars(select(Job).where(Job.dataset_id == dataset_id).order_by(Job.created_at.desc()).limit(200)))
        names = {}
        for key, name in db.execute(select(Picture.source_key, Picture.source).where(Picture.dataset_id == dataset_id).order_by(Picture.position)):
            names.setdefault(key, name)
        return {**dataset_json(dataset, counts_of(db, Picture.dataset_id == dataset_id)), "sourceNames": sorted(names.values()),
                "releases": [release_json(row) for row in releases],
                "labelling": next((job_json(job) for job in jobs if job.kind == "LABEL"), None),
                "exams": [job_json(job) for job in jobs if job.kind == "EXAM"]}


@router.post("/releases/{release_id}/download")
def ask_for_download(release_id: str, _: dict = Depends(manager)) -> dict:
    """The browser itself saves large files and sends no token then, so it gets an address that works once."""
    with Session(engine) as db:
        row = db.get(Release, release_id)
        if row is None:
            raise HTTPException(404, "Không tìm thấy bản chốt này.")
        files = db.scalars(select(ReleasePicture.sha256).where(ReleasePicture.release_id == release_id))
        if not all(pictures.path_of(row.dataset_id, sha256).is_file() for sha256 in files):
            raise HTTPException(409, "Có ảnh trong bản này bị mất file nên không tải về được.")
    ticket, now = secrets.token_urlsafe(32), time.monotonic()
    with _tickets_lock:
        for old in [key for key, (_, until) in _tickets.items() if until < now]:
            del _tickets[old]
        _tickets[ticket] = release_id, now + TICKET_SECONDS
    return {"path": f"/modelservice/downloads/{ticket}"}


@router.get("/downloads/{ticket}")
def download(ticket: str) -> StreamingResponse:
    with _tickets_lock:
        release_id, until = _tickets.pop(ticket, ("", 0.0))
    with Session(engine) as db:
        row = db.get(Release, release_id) if time.monotonic() < until else None
        if row is None:
            raise HTTPException(404, "Đường tải này đã hết hạn. Hãy bấm Tải về lần nữa.")
        dataset = db.get_one(Dataset, row.dataset_id)
        name = f"{purpose_key(dataset.name)[:60] or 'bo-anh'}-ban-{row.number}.zip"
        about = {"name": dataset.name, "origin": dataset.origin, "license": dataset.license, "release": row.number}
    return StreamingResponse(packed(row, about), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


class Outgoing:
    """What zipfile writes, handed on piece by piece instead of being collected on disk."""

    def __init__(self) -> None:
        self.pieces: list[bytes] = []

    def write(self, data) -> int:
        self.pieces.append(bytes(data))
        return len(data)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        taken, self.pieces = b"".join(self.pieces), []
        return taken


def yolo_lines(row: ReleasePicture) -> str:
    """Class, then center and size as shares of the picture."""
    lines = []
    for item in row.boxes:
        x1, y1, x2, y2 = item["box"]
        shares = (x1 + x2) / 2 / row.width, (y1 + y2) / 2 / row.height, (x2 - x1) / row.width, (y2 - y1) / row.height
        lines.append(f"{item['kind']} " + " ".join(f"{share:.6f}" for share in shares) + "\n")
    return "".join(lines)


def put(target: zipfile.ZipFile, made: Release, row: ReleasePicture) -> str:
    name, folder = row.sha256[:20], FOLDERS[row.part]
    target.write(pictures.path_of(made.dataset_id, row.sha256), f"images/{folder}/{name}.jpg")
    target.writestr(f"labels/{folder}/{name}.txt", yolo_lines(row))
    return name


def packed_to_learn(made: Release) -> Iterator[bytes]:
    """For the training computer: without the exam, so that nobody can say it was learned from."""
    out = Outgoing()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as target:
        with Session(engine) as db:
            rows = db.scalars(select(ReleasePicture).where(ReleasePicture.release_id == made.id, ReleasePicture.part != EXAM)).all()
        for row in rows:
            put(target, made, row)
            yield out.take()
    yield out.take()


def packed(made: Release, about: dict) -> Iterator[bytes]:
    """All of it, for people."""
    out = Outgoing()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as target:
        names = "".join(f"  {index}: {json.dumps(name, ensure_ascii=False)}\n" for index, name in enumerate(made.classes))
        target.writestr("data.yaml", "path: .\n" + "".join(
            f"{folder}: images/{folder}\n" for folder in FOLDERS.values()) + f"names:\n{names}")
        target.writestr("about.json", json.dumps(about, ensure_ascii=False, indent=2))
        with Session(engine) as db:  # given back before the first byte leaves: a slow download may take an hour
            rows = db.scalars(select(ReleasePicture).where(ReleasePicture.release_id == made.id).order_by(ReleasePicture.sha256)).all()
        sources = {}
        for row in rows:
            sources[put(target, made, row)] = row.source
            yield out.take()
        target.writestr("sources.json", json.dumps(sources, ensure_ascii=False, indent=0))
    yield out.take()
