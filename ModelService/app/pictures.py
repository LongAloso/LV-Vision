"""Picture files on disk: DATASET_DIR/<dataset>/<checksum>.jpg, each with a small copy for overviews."""

import hashlib
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import BinaryIO, NamedTuple

from app.files import Refused, output_apart, read_answer, run_apart

FOLDER = Path(os.getenv("DATASET_DIR", "/data/datasets"))
MAX_PICTURE_BYTES = 15 * 1024 ** 2
MAX_TOTAL_BYTES = 10 * 1024 ** 3
KEEP_FREE_BYTES = 5 * 1024 ** 3
BROKEN_PICTURE = "Không đọc được ảnh. Ảnh bị hỏng hoặc quá nặng."
_two_at_a_time = threading.Semaphore(2)


class Kept(NamedTuple):
    sha256: str
    width: int
    height: int
    size: int


def path_of(dataset_id: str, sha256: str, small: bool = False) -> Path:
    return FOLDER / dataset_id / f"{sha256}{'.small' if small else ''}.jpg"


def start_clean() -> None:
    """Halves of pictures that were arriving when the service stopped."""
    shutil.rmtree(FOLDER / ".arriving", ignore_errors=True)


def check_room(used: int) -> None:
    if used >= MAX_TOTAL_BYTES:
        raise Refused(f"Các bộ ảnh đã dùng hết {MAX_TOTAL_BYTES // 1024 ** 3} GB. Hãy tải về rồi xóa bộ ảnh cũ.")
    FOLDER.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(FOLDER).free < KEEP_FREE_BYTES:
        raise Refused("Ổ đĩa sắp đầy nên chưa nhận thêm ảnh. Hãy dọn ổ đĩa.")


def kept(facts: dict, large: Path, small: Path) -> Kept:
    content = large.read_bytes()
    return Kept(hashlib.sha256(content).hexdigest(), facts["width"], facts["height"], len(content) + small.stat().st_size)


def move_in(dataset_id: str, sha256: str, large: Path, small: Path) -> None:
    target = path_of(dataset_id, sha256)
    target.parent.mkdir(exist_ok=True)
    small.replace(path_of(dataset_id, sha256, small=True))
    large.replace(target)


class Arriving:
    """A converted picture that is not part of a dataset yet: `kept` says what it is, `move_in` adds it."""

    def __init__(self, source: BinaryIO) -> None:
        (FOLDER / ".arriving").mkdir(parents=True, exist_ok=True)
        self._folder = tempfile.TemporaryDirectory(dir=FOLDER / ".arriving")
        self._source = source

    def __enter__(self) -> "Arriving":
        try:
            raw, self._large, self._small = (Path(self._folder.name) / name for name in ("raw", "large", "small"))
            with raw.open("wb") as target:
                shutil.copyfileobj(self._source, target)
            with _two_at_a_time:
                facts = run_apart("app.picture", str(raw), str(self._large), str(self._small), seconds=30,
                                  broken=BROKEN_PICTURE)
            self.kept = kept(facts, self._large, self._small)
        except BaseException:
            self._folder.cleanup()
            raise
        return self

    def move_in(self, dataset_id: str) -> None:
        move_in(dataset_id, self.kept.sha256, self._large, self._small)

    def __exit__(self, *_) -> None:
        self._folder.cleanup()


class ArrivingTogether:
    """The same for many pictures that lie one after another in `source`, converted in one process: `kept` or why not."""

    def __init__(self, source: BinaryIO, sizes: list[int]) -> None:
        (FOLDER / ".arriving").mkdir(parents=True, exist_ok=True)
        self._folder = tempfile.TemporaryDirectory(dir=FOLDER / ".arriving")
        self._source, self._sizes = source, sizes
        self.kept: list[Kept | Refused] = []

    def _files(self, number: int) -> tuple[Path, Path]:
        return tuple(Path(self._folder.name) / f"{number}.{kind}" for kind in ("large", "small"))

    def __enter__(self) -> "ArrivingTogether":
        try:
            for number, size in enumerate(self._sizes):
                (Path(self._folder.name) / f"{number}.raw").write_bytes(self._source.read(size))
            with _two_at_a_time:
                while (first := len(self.kept)) < len(self._sizes):
                    count = len(self._sizes) - first
                    lines = output_apart("app.picture", "many", self._folder.name, str(first), str(count), seconds=30 + 2 * count).splitlines()
                    # Where it broke off lies a picture that is too much for it; go on behind that one.
                    for line in lines[:count] if len(lines) >= count else [*lines, b""]:
                        try:
                            self.kept.append(kept(read_answer(line, BROKEN_PICTURE), *self._files(len(self.kept))))
                        except Refused as exc:
                            self.kept.append(exc)
        except BaseException:
            self._folder.cleanup()
            raise
        return self

    def move_in(self, number: int, dataset_id: str) -> None:
        move_in(dataset_id, self.kept[number].sha256, *self._files(number))

    def __exit__(self, *_) -> None:
        self._folder.cleanup()


def remove(dataset_id: str, sha256: str) -> None:
    for small in (False, True):
        path_of(dataset_id, sha256, small).unlink(missing_ok=True)


def remove_all(dataset_id: str) -> None:
    shutil.rmtree(FOLDER / dataset_id, ignore_errors=True)
