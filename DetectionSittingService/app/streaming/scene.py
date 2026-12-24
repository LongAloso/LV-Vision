"""Notice when a camera sends pictures that show nothing: covered, unplugged lens, or pitch dark.

Such a camera looks healthy to everything else, and the AI simply finds nobody.
"""

import cv2
import numpy as np


# Measured on 204 pictures of rooms: at least 62% of the grid shows some detail. The same
# pictures blurred, blacked out or fogged, with the camera's date and name on top: at most 22%.
MIN_DETAILED_SHARE = 0.35
MIN_STEP = 8  # brightness change between neighbours that counts as detail
BLIND_SECONDS = 10.0
CLEAR_SECONDS = 2.0
CHECK_SECONDS = 1.0
_WIDTH, _HEIGHT, _COLUMNS, _ROWS = 161, 81, 8, 8


def detailed_share(image: np.ndarray) -> float:
    """Share of an 8 x 8 grid with at least one visible edge."""
    small = cv2.resize(image, (_WIDTH, _HEIGHT), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.int16)
    edges = np.maximum(np.abs(np.diff(gray, axis=1))[:-1], np.abs(np.diff(gray, axis=0))[:, :-1])
    cells = edges.reshape(_ROWS, (_HEIGHT - 1) // _ROWS, _COLUMNS, (_WIDTH - 1) // _COLUMNS)
    return float((cells.max(axis=(1, 3)) > MIN_STEP).mean())


class SceneWatch:
    """One instance per camera; `now` is the time the frame was read, in seconds."""

    def __init__(self) -> None:
        self.blind = False
        self._checked_at = 0.0
        self._differs_since: float | None = None

    def update(self, image: np.ndarray, now: float) -> None:
        if now - self._checked_at < CHECK_SECONDS:
            return
        self._checked_at = now
        if (detailed_share(image) < MIN_DETAILED_SHARE) == self.blind:
            self._differs_since = None
            return
        if self._differs_since is None:
            self._differs_since = now
        if now - self._differs_since >= (CLEAR_SECONDS if self.blind else BLIND_SECONDS):
            self.blind, self._differs_since = not self.blind, None

    def reset(self) -> None:
        self.__init__()
