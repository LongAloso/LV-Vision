"""Model files on disk. A file is checked in a separate process before it is kept."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

FOLDER = Path(os.getenv("MODEL_DIR", "/data/models"))
MAX_MODEL_BYTES = 200 * 1024 ** 2
KEEP_FREE_BYTES = 2 * 1024 ** 3
PROBE_SECONDS = 60
SECONDS_PER_PICTURE = 20
NOTHING_SECRET = {"PYTHONPATH": str(Path(__file__).resolve().parents[1]), "PATH": os.defpath, "LANG": "C.UTF-8"}
BROKEN_MODEL = "Không mở được model. File bị hỏng, hoặc model quá lớn cho máy này."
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


def read_answer(line: bytes, broken: str) -> dict:
    try:
        answer = json.loads(line)
    except ValueError as exc:
        raise Refused(broken) from exc
    if "refused" in answer:
        raise Refused(answer["refused"])
    return answer


def output_apart(module: str, *arguments: str, seconds: int) -> bytes:
    """The file comes from outside: it is opened by a process without our passwords and with limits."""
    with tempfile.TemporaryDirectory() as empty:
        try:
            return subprocess.run([sys.executable, "-m", module, *arguments], cwd=empty, capture_output=True,
                                  timeout=seconds, env=NOTHING_SECRET).stdout
        except subprocess.TimeoutExpired as exc:
            raise Refused("File xử lý quá lâu nên đã bị dừng.") from exc


def run_apart(module: str, *arguments: str, seconds: int, broken: str) -> dict:
    return read_answer(output_apart(module, *arguments, seconds=seconds), broken)


def probe(*arguments: str) -> dict:
    with _one_at_a_time:
        return run_apart("app.probe", *arguments, seconds=PROBE_SECONDS, broken=BROKEN_MODEL)


def look_through(sha256: str, confidence: float, pictures: list[Path]) -> Iterator[dict]:
    """What the model finds in each picture, one after another. Closing the iterator ends the process."""
    with _one_at_a_time, tempfile.TemporaryDirectory() as empty:
        process = subprocess.Popen([sys.executable, "-m", "app.probe", "many", str(path_of(sha256)), str(confidence),
                                    *map(str, pictures)], cwd=empty, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   env=NOTHING_SECRET)
        limit = threading.Timer(PROBE_SECONDS + SECONDS_PER_PICTURE * len(pictures), process.kill)
        limit.start()
        try:
            for _ in pictures:
                yield read_answer(process.stdout.readline(), BROKEN_MODEL)
        finally:
            limit.cancel()
            process.kill()
            process.stdout.close()
            process.wait()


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
