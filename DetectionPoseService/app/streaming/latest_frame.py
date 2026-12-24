"""Read a camera continuously and hand over only its newest frame.

FFmpeg and TCP queue frames that nobody reads. When inference is slower than the camera,
reading and inferring in one thread therefore analyses older and older images.
"""

import threading
import time
from dataclasses import dataclass

import numpy as np

from app.streaming.buffer import FrameBuffer


@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    read_at: float  # wall-clock seconds when the frame arrived


class FrameGrabber:
    """Owns `capture` (an opened cv2.VideoCapture) and releases it when reading ends.

    Every frame is grabbed, but only the ones needed for analysis or for the clip buffer
    are converted to an image, which is the expensive part.
    """

    def __init__(self, capture, buffer: FrameBuffer, sample_interval: float) -> None:
        self.capture = capture
        self.buffer = buffer
        self.sample_interval = sample_interval
        self.received = 0
        self.closed = False
        self._stopping = False
        self._wanted = False
        self._frame: Frame | None = None
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._run, name="frame-grabber", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        self._thread.join(timeout=5)

    def next_frame(self, timeout: float) -> Frame | None:
        """Wait for a frame that arrives after this call; None on timeout or end of stream."""
        with self._changed:
            self._frame, self._wanted = None, True
            self._changed.wait_for(lambda: self._frame is not None or self.closed, timeout)
            self._wanted = False
            return self._frame

    def _run(self) -> None:
        next_sample = 0.0
        try:
            while not self._stopping and self.capture.grab():
                self.received += 1
                read_at, now = time.time(), time.monotonic()
                sample_due = now >= next_sample - 0.02
                if not (sample_due or self._wanted):
                    continue
                ok, image = self.capture.retrieve()
                if not ok:
                    break
                with self._changed:
                    if self._wanted:
                        self._frame = Frame(image, read_at)
                        self._changed.notify_all()
                if sample_due:
                    on_time = next_sample + self.sample_interval
                    next_sample = on_time if on_time > now else now + self.sample_interval
                    self.buffer.add(read_at, image)
        finally:
            self.capture.release()
            with self._changed:
                self.closed = True
                self._changed.notify_all()
