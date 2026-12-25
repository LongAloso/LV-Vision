"""Which AI models there are, how good they are, and which one is in use for each purpose.

The pictures to teach and examine them with are in datasets.py, jobs.py and releases.py."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import datasets, files, jobs, pictures, releases, trainings
from app.auth import manager, reader
from app.forms import name_of, read_form
from app.store import ACTIVE, DONE, RETIRED, RUNNING, Dataset, Job, ModelVersion, Release, engine, initialize, lock_purpose, now_utc
from app.versions import NewModel, add, as_json, forget

MAX_IMAGE_BYTES = 15 * 1024 ** 2
# These lie inside the detector's own image and change only with a new version of the software.
BUILT_IN = [{"name": "Người và khung xương", "model": "YOLO11s-pose", "license": "AGPL-3.0",
             "usedFor": "Ngồi, vào vùng cấm, bị ngã, nằm bất động"}]


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    pictures.start_clean()
    jobs.worker.when_idle = trainings.next_exam
    jobs.worker.start()
    yield
    jobs.worker.stop()
    engine.dispose()


app = FastAPI(title="LV Vision Model Service", lifespan=lifespan)
for part in (datasets, jobs, releases, trainings):
    app.include_router(part.router)
app.include_router(trainings.inside)  # for the training computer; the gateway only passes on what is below /api


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict", 411: "length_required",
            413: "too_large", 422: "validation_error", 503: "dependency_unavailable"}.get(exc.status_code, "bad_request")
    return JSONResponse(status_code=exc.status_code, content={"code": code, "message": str(exc.detail)})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"code": "validation_error",
                                                 "message": f"Dữ liệu không hợp lệ: {exc.errors()[0]['msg']}"})


FIELD_NAMES = {"purpose": "Dùng để nhận ra", "learnedFrom": "Học từ dữ liệu nào", "license": "Giấy phép", "note": "Ghi chú",
               "foundPercent": "Tìm ra", "rightPercent": "Báo đúng"}


def last_exams(db: Session) -> dict[str, dict]:
    """What this system itself measured, unlike the percentages somebody typed in."""
    rows = db.execute(select(Job, Release.number, Dataset.name).join(Release, Release.id == Job.release_id).join(
        Dataset, Dataset.id == Job.dataset_id).where(Job.kind == "EXAM", Job.state == DONE).order_by(Job.finished_at))
    return {job.model_id: {"foundPercent": job.result["foundPercent"], "rightPercent": job.result["rightPercent"],
                           "confidence": job.confidence, "releaseId": job.release_id, "release": number, "dataset": name}
            for job, number, name in rows}


def found(db: Session, model_id: str) -> ModelVersion:
    row = db.get(ModelVersion, model_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy model này. Có thể nó đã bị xóa.")
    return row


@app.get("/health")
def health() -> dict:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1 FROM model.versions LIMIT 1"))
    return {"status": "OK", "service": "model-service"}


@app.get("/api/models")
def list_models(_: dict = Depends(reader)) -> dict:
    with Session(engine) as db:
        rows = db.scalars(select(ModelVersion).order_by(ModelVersion.purpose, ModelVersion.version.desc()))
        exams = last_exams(db)
        return {"items": [as_json(row, exams.get(row.id)) for row in rows], "builtIn": BUILT_IN,
                "maxBytes": files.MAX_MODEL_BYTES}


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
        if db.scalar(select(Job.id).where(Job.model_id == model_id, Job.state == RUNNING)):
            raise HTTPException(409, "AI đang làm việc bằng bản này. Hãy chờ xong hoặc dừng việc đó trước khi xóa.")
        sha256 = row.sha256
        db.delete(row)
        db.commit()
    forget(sha256)
