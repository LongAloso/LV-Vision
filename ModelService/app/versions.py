"""Adding a version of a model to the list, whoever brings it: a person or the training computer."""

from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import files
from app.forms import name_of
from app.store import ModelVersion, engine, lock_purpose, purpose_key


class NewModel(BaseModel):
    purpose: str = Field(min_length=2, max_length=80)
    learnedFrom: str = Field(min_length=2, max_length=500)
    license: str = Field(min_length=2, max_length=120)
    note: str = Field(default="", max_length=1000)
    foundPercent: float | None = Field(default=None, ge=0, le=100)
    rightPercent: float | None = Field(default=None, ge=0, le=100)


def as_json(row: ModelVersion, exam: dict | None = None) -> dict:
    return {"id": row.id, "purpose": row.purpose, "purposeName": row.purpose_name, "version": row.version,
            "state": row.state, "classes": row.classes, "width": row.width, "height": row.height,
            "sha256": row.sha256, "sizeBytes": row.size_bytes, "learnedFrom": row.learned_from,
            "license": row.license, "note": row.note, "foundPercent": row.found_percent,
            "rightPercent": row.right_percent, "createdBy": row.created_by, "createdAt": row.created_at.isoformat(),
            "usedBy": row.used_by, "usedSince": row.used_since.isoformat() if row.used_since else None,
            "fileMissing": not files.path_of(row.sha256).is_file(), "exam": exam}


def forget(sha256: str) -> None:
    """The file goes, unless a version still uses it."""
    with Session(engine) as db:
        if not db.scalar(select(ModelVersion.id).where(ModelVersion.sha256 == sha256).limit(1)):
            files.path_of(sha256).unlink(missing_ok=True)


def add(details: NewModel, source, user: dict, classes: list[str] | None = None) -> dict:
    """`classes`: what it has to know, if that is certain."""
    purpose = purpose_key(details.purpose)
    if not purpose:
        raise HTTPException(422, "Dùng để nhận ra: hãy ghi bằng chữ hoặc số.")
    try:
        sha256, size, facts = files.keep(source)
    except files.Refused as exc:
        raise HTTPException(422, str(exc)) from exc
    if classes and facts["classes"] != classes:
        forget(sha256)
        raise HTTPException(422, "Model nhận ra những loại khác với bộ ảnh.")
    with Session(engine) as db:
        lock_purpose(db, purpose)
        same = db.scalar(select(ModelVersion).where(ModelVersion.purpose == purpose, ModelVersion.sha256 == sha256))
        if same:
            raise HTTPException(409, f"File này đã có sẵn: {same.purpose_name}, bản {same.version}.")
        first = db.scalar(select(ModelVersion).where(ModelVersion.purpose == purpose).limit(1))
        last = db.scalar(select(func.max(ModelVersion.version)).where(ModelVersion.purpose == purpose)) or 0
        row = ModelVersion(
            id=f"model-{uuid4().hex[:12]}", purpose=purpose, version=last + 1,
            purpose_name=first.purpose_name if first else " ".join(details.purpose.split()),
            classes=facts["classes"], width=facts["width"], height=facts["height"], sha256=sha256, size_bytes=size,
            learned_from=details.learnedFrom.strip(), license=details.license.strip(), note=details.note.strip(),
            found_percent=details.foundPercent, right_percent=details.rightPercent, created_by=name_of(user))
        db.add(row)
        db.commit()
        return as_json(row)
