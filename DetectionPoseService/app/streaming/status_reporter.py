"""Send camera status outside the analysis loop, so a slow camera-service cannot delay frames."""

import threading
from collections.abc import Callable


class StatusReporter:
    """Keeps only the newest status: an outdated FPS figure is not worth sending."""

    def __init__(self, send: Callable[..., None]) -> None:
        self._send = send
        self._pending: tuple | None = None
        self._closing = False
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._run, name="camera-status", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def push(self, *status) -> None:
        with self._changed:
            self._pending = status
            self._changed.notify_all()

    def close(self) -> None:
        """Deliver the last status, then stop."""
        with self._changed:
            self._closing = True
            self._changed.notify_all()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        while True:
            with self._changed:
                self._changed.wait_for(lambda: self._pending is not None or self._closing)
                status, self._pending = self._pending, None
            if status is None:
                return
            self._send(*status)
