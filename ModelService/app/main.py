"""Which AI models there are, how good they are, and which one is in use for each purpose."""

from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import files
from app.auth import manager, reader
from app.store import ACTIVE, RETIRED, ModelVersion, engine, initialize, lock_purpose, now_utc, purpose_key

MAX_IMAGE_BYTES = 15 * 1024 ** 2
FORM_ROOM = 1024 ** 2  # for the texts sent along with a file
# These lie inside the detector's own image and change only with a new version of the software.
BUILT_IN = [{"name": "Người và khung xương", "model": "YOLO11s-pose", "license": "AGPL-3.0",
             "usedFor": "Ngồi, vào vùng cấm, bị ngã, nằm bất động"}]


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    yield
    engine.dispose()


app = FastAPI(title="LV-Vision Model Service", lifespan=lifespan)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict", 411: "length_required",
            413: "too_large", 422: "validation_error", 503: "dependency_unavailable"}.get(exc.status_code, "bad_request")
    return JSONResponse(status_code=exc.status_code, content={"code": code, "message": str(exc.detail)})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"code": "validation_error",
                                                 "message": f"Dữ liệu không hợp lệ: {exc.errors()[0]['msg']}"})


class NewModel(BaseModel):
    purpose: str = Field(min_length=2, max_length=80)
    learnedFrom: str = Field(min_length=2, max_length=500)
    license: str = Field(min_length=2, max_length=120)
    note: str = Field(default="", max_length=1000)
    foundPercent: float | None = Field(default=None, ge=0, le=100)
    rightPercent: float | None = Field(default=None, ge=0, le=100)


FIELD_NAMES = {"purpose": "Dùng để nhận ra", "learnedFrom": "Học từ dữ liệu nào", "license": "Giấy phép", "note": "Ghi chú",
               "foundPercent": "Tìm ra", "rightPercent": "Báo đúng"}


def as_json(row: ModelVersion) -> dict:
    return {"id": row.id, "purpose": row.purpose, "purposeName": row.purpose_name, "version": row.version,
            "state": row.state, "classes": row.classes, "width": row.width, "height": row.height,
            "sha256": row.sha256, "sizeBytes": row.size_bytes, "learnedFrom": row.learned_from,
            "license": row.license, "note": row.note, "foundPercent": row.found_percent,
            "rightPercent": row.right_percent, "createdBy": row.created_by, "createdAt": row.created_at.isoformat(),
            "usedBy": row.used_by, "usedSince": row.used_since.isoformat() if row.used_since else None,
            "fileMissing": not files.path_of(row.sha256).is_file()}


def name_of(user: dict) -> str:
    return str(user.get("fullName") or user.get("userName") or user["userId"])[:160]


def found(db: Session, model_id: str) -> ModelVersion:
    row = db.get(ModelVersion, model_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy model này. Có thể nó đã bị xóa.")
    return row


async def read_form(request: Request, limit: int, too_large: str):
    """Called after the permission check: a declared file parameter would be received before it."""
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise HTTPException(411, "Yêu cầu không cho biết dung lượng.")
    if int(length) > limit + FORM_ROOM:
        raise HTTPException(413, too_large)
    form = await request.form(max_files=1, max_fields=10)
    file = form.get("file")
    if file is None or isinstance(file, str):
        await form.close()
        raise HTTPException(422, "Chưa chọn file.")
    return form, file


@app.get("/health")
def health() -> dict:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1 FROM model.versions LIMIT 1"))
    return {"status": "OK", "service": "model-service"}


@app.get("/api/models")
def list_models(_: dict = Depends(reader)) -> dict:
    with Session(engine) as db:
        rows = db.scalars(select(ModelVersion).order_by(ModelVersion.purpose, ModelVersion.version.desc()))
        return {"items": [as_json(row) for row in rows], "builtIn": BUILT_IN,
                "maxBytes": files.MAX_MODEL_BYTES}


def add(details: NewModel, source, user: dict) -> dict:
    purpose = purpose_key(details.purpose)
    if not purpose:
        raise HTTPException(422, "Dùng để nhận ra: hãy ghi bằng chữ hoặc số.")
    try:
        sha256, size, facts = files.keep(source)
    except files.Refused as exc:
        raise HTTPException(422, str(exc)) from exc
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


@app.post("/api/models", status_code=201)
async def add_model(request: Request, user: dict = Depends(manager)) -> dict:
    form, file = await read_form(request, files.MAX_MODEL_BYTES,
                                 f"File quá lớn. Mỗi model tối đa {files.MAX_MODEL_BYTES // 1024 ** 2} MB.")
    try:
        if not (file.filename or "").lower().endswith(".onnx"):
            raise HTTPException(422, "Chỉ nhận model ONNX (đuôi .onnx). File .pt có thể chứa mã độc nên không được nhận.")
        try:
            details = NewModel(**{key: value.strip() for key, value in form.items()
                                  if key in NewModel.model_fields and isinstance(value, str) and value.strip()})
        except ValidationError as exc:
            raise HTTPException(422, f"{FIELD_NAMES[str(exc.errors()[0]['loc'][0])]}: chưa điền hoặc chưa đúng.") from exc
        return await run_in_threadpool(add, details, file.file, user)
    finally:
        await form.close()


@app.post("/api/models/{model_id}/use")
def use_model(model_id: str, user: dict = Depends(manager)) -> dict:
    """Also the way back: the version used before is chosen again."""
    with Session(engine) as db:
        purpose = found(db, model_id).purpose
        lock_purpose(db, purpose)
        db.expire_all()
        row = found(db, model_id)
        if row.state != ACTIVE:
            if not files.is_intact(row.sha256):
                raise HTTPException(409, "File của bản này bị mất hoặc bị hỏng nên không dùng được. Hãy xóa rồi thêm lại.")
            for other in db.scalars(select(ModelVersion).where(ModelVersion.purpose == purpose, ModelVersion.state == ACTIVE)):
                other.state = RETIRED
            db.flush()  # never two in use, not even inside the transaction
            row.state, row.used_by, row.used_since = ACTIVE, name_of(user), now_utc()
            db.commit()
        return as_json(row)


def try_model(model_id: str, image, confidence: float) -> dict:
    with Session(engine) as db:
        sha256 = found(db, model_id).sha256
    if not files.path_of(sha256).is_file():
        raise HTTPException(409, "File của bản này bị mất. Hãy xóa rồi thêm lại.")
    try:
        return files.try_out(sha256, image, confidence)
    except files.Refused as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/models/{model_id}/try")
async def try_on_picture(model_id: str, request: Request, _: dict = Depends(manager)) -> dict:
    form, file = await read_form(request, MAX_IMAGE_BYTES, "Ảnh quá lớn. Mỗi ảnh tối đa 15 MB.")
    try:
        try:
            confidence = float(str(form.get("confidence", "0.25")))
        except ValueError:
            confidence = -1
        if not 0.01 <= confidence <= 1:
            raise HTTPException(422, "Mức chắc chắn phải từ 1% đến 100%.")
        return await run_in_threadpool(try_model, model_id, file.file, confidence)
    finally:
        await form.close()


@app.delete("/api/models/{model_id}", status_code=204)
def delete_model(model_id: str, _: dict = Depends(manager)) -> None:
    with Session(engine) as db:
        purpose = found(db, model_id).purpose
        lock_purpose(db, purpose)
        db.expire_all()
        row = found(db, model_id)
        if row.state == ACTIVE:
            raise HTTPException(409, "Bản này đang được dùng. Hãy chuyển sang bản khác trước khi xóa.")
        sha256 = row.sha256
        db.delete(row)
        db.commit()
        if not db.scalar(select(ModelVersion.id).where(ModelVersion.sha256 == sha256).limit(1)):
            files.path_of(sha256).unlink(missing_ok=True)
