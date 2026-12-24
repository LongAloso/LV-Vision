"""Delete evidence older than 30 days. Unless deleting is turned on, only report what is too old."""

import json
import logging
import re
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.domain.rules import RULES


LOG = logging.getLogger(__name__)
VIETNAM = timezone(timedelta(hours=7))
KEEP_DAYS = 30
CHECK_SECONDS = 3600
DAY_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}")
EVIDENCE_NAME = re.compile(
    rf"({'|'.join(rule.evidence_prefix for rule in RULES.values())})-.+\.jpg|clip-.+\.(mp4|part)")


def wants_delete(setting: str) -> bool:
    """Deleted evidence cannot be brought back, so a typing mistake must leave deleting off."""
    return setting == "delete"


def _expired_folders(root: Path, now: datetime) -> list[Path]:
    oldest_kept = now.astimezone(VIETNAM).date() - timedelta(days=KEEP_DAYS)
    folders = []
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if not DAY_FOLDER.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        try:
            if date.fromisoformat(folder.name) < oldest_kept:
                folders.append(folder)
        except ValueError:  # looks like a date but is not one
            continue
    return folders


def clean(root: Path, now: datetime, *, delete: bool) -> dict:
    """Touch only files this service writes itself, directly inside a day folder."""
    remaining = remaining_bytes = deleted = 0
    for folder in _expired_folders(root, now):
        for path in sorted(folder.iterdir()):
            if not EVIDENCE_NAME.fullmatch(path.name) or path.is_symlink() or not path.is_file():
                continue
            size = path.stat().st_size
            if delete:
                try:
                    path.unlink()
                    deleted += 1
                    continue
                except OSError as exc:
                    LOG.warning("Cannot delete %s: %s", path, type(exc).__name__)
            remaining += 1
            remaining_bytes += size
        if delete and not any(folder.iterdir()):
            folder.rmdir()
    return {"checkedAt": now.astimezone(timezone.utc).isoformat(), "keepDays": KEEP_DAYS, "enabled": delete,
            "expiredFiles": remaining, "expiredBytes": remaining_bytes, "deletedFiles": deleted}


class RetentionWorker:
    """Checks at start and every hour; system-service reads the result from the state file."""

    def __init__(self, root: Path, *, delete: bool = False) -> None:
        self.root = root
        self.delete = delete
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="evidence-retention", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=4)

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.check()
            except Exception:
                LOG.exception("Evidence cleanup failed; trying again later")
            self.stop_event.wait(CHECK_SECONDS)

    def check(self) -> None:
        report = clean(self.root, datetime.now(VIETNAM), delete=self.delete)
        if report["deletedFiles"]:
            LOG.warning("Deleted %s evidence files older than %s days", report["deletedFiles"], KEEP_DAYS)
        state = self.root / ".state" / "retention.json"
        state.parent.mkdir(parents=True, exist_ok=True)
        partial = state.with_suffix(".part")
        partial.write_text(json.dumps(report), encoding="utf-8")
        partial.replace(state)
