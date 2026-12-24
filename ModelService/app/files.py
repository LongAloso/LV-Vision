"""Model files on disk. A file is checked in a separate process before it is kept."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import BinaryIO

FOLDER = Path(os.getenv("MODEL_DIR", "/data/models"))
MAX_MODEL_BYTES = 200 * 1024 ** 2
KEEP_FREE_BYTES = 2 * 1024 ** 3
PROBE_SECONDS = 60
_one_at_a_time = threading.Lock()  # a large model takes a few cores and up to a gigabyte


class Refused(Exception):
    """Told to the person as it is."""


def path_of(sha256: str) -> Path:
    return FOLDER / f"{sha256}.onnx"


def is_intact(sha256: str) -> bool:
    try:
        with path_of(sha256).open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == sha256
    except OSError:
        return False


def probe(*arguments: str) -> dict:
    """The file comes from outside: it is opened by a process without our passwords and with limits."""
    root = Path(__file__).resolve().parents[1]
    with _one_at_a_time, tempfile.TemporaryDirectory() as empty:
        try:
            done = subprocess.run([sys.executable, "-m", "app.probe", *arguments], cwd=empty, capture_output=True,
                                  timeout=PROBE_SECONDS, env={"PYTHONPATH": str(root), "PATH": os.defpath, "LANG": "C.UTF-8"})
        except subprocess.TimeoutExpired as exc:
            raise Refused("Model chạy quá lâu nên đã bị dừng.") from exc
    try:
        answer = json.loads(done.stdout)
    except ValueError as exc:
        raise Refused("Không mở được model. File bị hỏng, hoặc model quá lớn cho máy này.") from exc
    if "refused" in answer:
        raise Refused(answer["refused"])
    return answer


def keep(source: BinaryIO) -> tuple[str, int, dict]:
    """Checksum, size and what the model says about itself."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(FOLDER).free < KEEP_FREE_BYTES + MAX_MODEL_BYTES:
        raise Refused("Ổ đĩa sắp đầy nên chưa nhận thêm model. Hãy xóa bớt bản cũ hoặc dọn ổ đĩa.")
    handle, name = tempfile.mkstemp(dir=FOLDER, suffix=".part")
    partial, digest, size = Path(name), hashlib.sha256(), 0
    try:
        with os.fdopen(handle, "wb") as target:
            while chunk := source.read(1024 ** 2):
                size += len(chunk)
                digest.update(chunk)
                target.write(chunk)
        facts = probe("inspect", str(partial))
        partial.replace(path_of(digest.hexdigest()))
        return digest.hexdigest(), size, facts
    finally:
        partial.unlink(missing_ok=True)


def try_out(sha256: str, image: BinaryIO, confidence: float) -> dict:
    """The picture is gone again as soon as the answer is there."""
    with tempfile.NamedTemporaryFile(suffix=".image") as copy:
        shutil.copyfileobj(image, copy)
        copy.flush()
        return probe("detect", str(path_of(sha256)), copy.name, str(confidence))
