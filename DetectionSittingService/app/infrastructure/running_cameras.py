"""Remember on disk which cameras people turned on, so a restart does not leave them off."""

import json
import logging
from pathlib import Path


LOG = logging.getLogger(__name__)


class RunningCameras:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> set[str]:
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(saved, list) or not all(isinstance(item, str) for item in saved):
                raise ValueError("not a list of camera ids")
            return set(saved)
        except FileNotFoundError:
            return set()
        except (OSError, ValueError) as exc:
            LOG.error("Cannot read %s (%s); cameras must be turned on by hand", self.path, exc)
            return set()

    def save(self, camera_ids: set[str]) -> None:
        """A disk problem must not stop anyone from turning a camera on or off."""
        partial = self.path.with_suffix(".part")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            partial.write_text(json.dumps(sorted(camera_ids)), encoding="utf-8")
            partial.replace(self.path)  # a power cut leaves the old or the new list, never half
        except OSError as exc:
            LOG.error("Cannot save %s (%s); the next restart may use an old list", self.path, exc)
