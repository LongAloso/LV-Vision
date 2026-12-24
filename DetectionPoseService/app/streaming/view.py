"""Notice when a camera no longer looks where it did: knocked, turned, or put back differently.

Its picture is fine and people are still found, but the zones now lie over other parts of the room.
"""

import logging
import threading
from pathlib import Path

import cv2
import numpy as np

from app.streaming.scene import MIN_DETAILED_SHARE, detailed_share


LOG = logging.getLogger(__name__)
CHECK_SECONDS = 5.0
LEARN_PICTURES = 12
MOVED_SECONDS = 30.0
BACK_SECONDS = 10.0
# Measured on 64 public clips and 47 pictures of a real camera, by day and by infrared. The same view,
# with people, furniture and lamps changing: 44% of the cells or more are found in place, and shifting the
# picture never finds more. Shifted by 3% of its width: found better elsewhere in 99%. A turn of 3 degrees
# around the lens is mostly missed, 6 degrees is found two times out of three.
MIN_IN_PLACE = 0.35
MIN_GAIN = 0.1
# Too few cells in place says "looks elsewhere" only while the picture shows as much as rooms normally do;
# in a nearly dark room the cells are lost in noise.
CLEAR_SHARE = 0.6
_WIDTH, _HEIGHT, _COLUMNS, _ROWS = 320, 176, 8, 8
_CELL_WIDTH, _CELL_HEIGHT = _WIDTH // _COLUMNS, _HEIGHT // _ROWS
_REACH_X, _REACH_Y = 48, 32  # how far a cell is looked for
_NEAR = 5  # this close still counts as in place
_SAME = 0.4  # likeness from which a cell counts as found


def outlines(image: np.ndarray) -> np.ndarray:
    """Edges in two directions."""
    small = cv2.resize(image, (_WIDTH, _HEIGHT), interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 1.0)
    return np.dstack([cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1)])


def compare(reference: np.ndarray, current: np.ndarray) -> tuple[float, float]:
    """Share of the reference's cells found in place, and the best share after shifting the whole picture."""
    current = cv2.copyMakeBorder(current, _REACH_Y, _REACH_Y, _REACH_X, _REACH_X, cv2.BORDER_CONSTANT)
    corners = [(row * _CELL_HEIGHT, column * _CELL_WIDTH) for row in range(_ROWS) for column in range(_COLUMNS)]
    cells = [reference[y:y + _CELL_HEIGHT, x:x + _CELL_WIDTH] for y, x in corners]
    strengths = [float(np.linalg.norm(cell)) for cell in cells]
    enough = np.median(strengths) / 2  # a bare wall matches anywhere
    found, used = np.zeros((2 * _REACH_Y + 1, 2 * _REACH_X + 1), np.float32), 0
    for (y, x), cell, strength in zip(corners, cells, strengths):
        if strength <= enough:
            continue
        around = current[y:y + _CELL_HEIGHT + 2 * _REACH_Y, x:x + _CELL_WIDTH + 2 * _REACH_X]
        likeness = np.nan_to_num(cv2.matchTemplate(around, cell, cv2.TM_CCORR_NORMED), posinf=0, neginf=0)
        found += cv2.dilate((likeness > _SAME).astype(np.uint8), np.ones((5, 5), np.uint8))
        used += 1
    if not used:
        return 1.0, 0.0
    in_place = float(found[_REACH_Y, _REACH_X]) / used
    found[_REACH_Y - _NEAR:_REACH_Y + _NEAR + 1, _REACH_X - _NEAR:_REACH_X + _NEAR + 1] = 0
    return in_place, float(found.max()) / used


def looks_moved(reference: np.ndarray, current: np.ndarray, detail: float) -> bool | None:
    """None: this picture cannot tell."""
    in_place, shifted = compare(reference, current)
    if shifted - in_place > MIN_GAIN:
        return True
    if in_place >= MIN_IN_PLACE:
        return False
    return True if detail >= CLEAR_SHARE else None


class ViewWatch:
    """One instance per camera. The remembered view is kept on disk: a camera is most often
    knocked or put back differently while it is unplugged."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.moved = False
        self._lock = threading.Lock()  # accept() comes from the web, update() from the camera's thread
        self._reference = self._load()
        self._start_over()

    def pause(self) -> None:
        """The video stopped; what was seen before does not count towards the waiting times."""
        with self._lock:
            self._start_over()

    def _start_over(self) -> None:
        self._pictures: list[np.ndarray] = []
        self._checked_at = 0.0
        self._differs_since: float | None = None

    def accept(self) -> None:
        """The camera looks the right way now: forget the old view and learn this one."""
        with self._lock:
            self._reference, self.moved = None, False
            self._start_over()
            if self.path:
                try:
                    self.path.unlink(missing_ok=True)
                except OSError as exc:
                    LOG.error("Cannot remove %s (%s); the old view returns after a restart", self.path, exc)

    def update(self, image: np.ndarray, now: float) -> None:
        if now - self._checked_at < CHECK_SECONDS:
            return
        with self._lock:
            self._checked_at = now
            detail = detailed_share(image)
            if detail < MIN_DETAILED_SHARE:
                return
            current = outlines(image)
            if self._reference is None:
                self._learn(current)
            else:
                self._judge(looks_moved(self._reference, current, detail), now)

    def _learn(self, current: np.ndarray) -> None:
        self._pictures.append(current)
        if len(self._pictures) < LEARN_PICTURES:
            return
        half = LEARN_PICTURES // 2
        first, second = (np.mean(part, axis=0) for part in (self._pictures[:half], self._pictures[half:]))
        self._pictures = self._pictures[half:]
        if looks_moved(first, second, 1.0):
            return  # still being aimed
        self._reference = (first + second) / 2  # people who walk about fade away
        self._pictures = []
        self._save()

    def _judge(self, moved: bool | None, now: float) -> None:
        if moved is None:
            return
        if moved == self.moved:
            self._differs_since = None
            return
        if self._differs_since is None:
            self._differs_since = now
        if now - self._differs_since >= (BACK_SECONDS if self.moved else MOVED_SECONDS):
            self.moved, self._differs_since = moved, None

    def _load(self) -> np.ndarray | None:
        if self.path is None or not self.path.exists():
            return None
        try:
            saved = np.load(self.path, allow_pickle=False)
            if saved.shape != (_HEIGHT, _WIDTH, 2) or not np.isfinite(saved).all():
                raise ValueError("not a view")
            return saved.astype(np.float32)
        except (OSError, ValueError, EOFError) as exc:
            LOG.error("Cannot read %s (%s); learning the view again", self.path, exc)
            return None

    def _save(self) -> None:
        if self.path is None:
            return
        partial = self.path.with_suffix(".part")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with partial.open("wb") as file:
                np.save(file, self._reference.astype(np.float16))
            partial.replace(self.path)
        except OSError as exc:
            LOG.error("Cannot save %s (%s); the view is learned again after a restart", self.path, exc)
