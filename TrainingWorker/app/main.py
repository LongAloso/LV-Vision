"""Asks ModelService every few seconds what to do, and looks after the process that does it (child.py).

It keeps nothing in its head: everything about a training lies in one folder, so it goes on after the computer was switched off.
"""

import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

LOG = logging.getLogger("training")
WORK = Path(os.getenv("WORK_DIR", "/data/training"))
EVERY_SECONDS = 5
STUCK_SECONDS = 600  # without a sign of life from the child
TRIES = 3  # after crashes without a finished round in between
SMALLEST_BATCH = 2
PAUSED, NO_MEMORY, TOLD = 3, 4, 5  # how the child ends, besides 0
CHILD = [sys.executable, "-m", "app.child"]


def read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write(path: Path, what: dict) -> None:
    """Never half: the computer may be switched off at any moment."""
    partial = path.with_suffix(".part")
    with partial.open("w", encoding="utf-8") as file:
        json.dump(what, file, ensure_ascii=False)
        file.flush()
        os.fsync(file.fileno())
    os.replace(partial, path)


class Card:
    """Name of the graphics card, or None. Asking takes a moment, so not every time."""

    def __init__(self) -> None:
        self._name, self._asked = None, float("-inf")

    def name(self) -> str | None:
        if time.monotonic() - self._asked > 60:
            self._asked = time.monotonic()
            try:
                done = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=20)
                self._name = done.stdout.strip().splitlines()[0][:120] if done.returncode == 0 and done.stdout.strip() else None
            except (OSError, subprocess.TimeoutExpired):
                self._name = None
        return self._name


class Learning:
    """One training: its folder, and the process working in it."""

    def __init__(self, order: dict) -> None:
        if not re.fullmatch(r"training-[0-9a-f]{12}", order["id"]):
            raise ValueError(order["id"])
        self.id, self.folder = order["id"], WORK / order["id"]
        self.folder.mkdir(parents=True, exist_ok=True)
        write(self.folder / "order.json", order)
        self.pause(False)
        self.outcome: dict | None = None  # {"step": ..., "problem": ...} once it is over
        self._held, self._crashes, self._rounds = False, 0, -1
        self._process = self._start()

    def status(self) -> dict:
        return read(self.folder / "status.json")

    def _start(self) -> subprocess.Popen:
        self._alive, self._beat, self._held = time.monotonic(), None, False
        # Its own group, so that its helpers are stopped with it.
        return subprocess.Popen([*CHILD, str(self.folder)], start_new_session=True)

    def _signal(self, what: int) -> None:
        try:
            os.killpg(self._process.pid, what)
        except ProcessLookupError:
            pass

    def hold(self, wanted: bool) -> None:
        if wanted != self._held and self._process.poll() is None:
            self._signal(signal.SIGSTOP if wanted else signal.SIGCONT)
            self._held, self._alive = wanted, time.monotonic()

    def pause(self, wanted: bool) -> None:
        """The child looks at the end of each round."""
        flag = self.folder / "pause"
        flag.touch() if wanted else flag.unlink(missing_ok=True)

    def kill(self) -> None:
        self._signal(signal.SIGKILL)
        self._process.wait()

    def look(self) -> None:
        """Start it again when it broke off, and notice when it is over."""
        if self.outcome:
            return
        status, code = self.status(), self._process.poll()
        if status.get("beat") != self._beat or self._held:
            self._beat, self._alive = status.get("beat"), time.monotonic()
        if code is None:
            if time.monotonic() - self._alive < STUCK_SECONDS:
                return
            LOG.warning("No sign of life for %s seconds; starting again", STUCK_SECONDS)
        self._signal(signal.SIGKILL)  # helpers may have outlived it
        self._process.wait()
        if code == 0:
            self.outcome = {"step": "SENDING"}
        elif code == PAUSED:
            self.outcome = {"step": "PAUSED"}
        elif code == TOLD:
            self.outcome = {"step": "FAILED", "problem": status.get("problem")}
        elif code == NO_MEMORY:
            batch = (status.get("batch") or 4) // 2
            if batch < SMALLEST_BATCH:
                self.outcome = {"step": "FAILED", "problem": "Card đồ họa không đủ bộ nhớ, kể cả khi học từng ít ảnh một. "
                                                             "Hãy đóng bớt chương trình đang dùng card, hoặc chọn cỡ ảnh nhỏ hơn."}
            else:
                write(self.folder / "limit.json", {"batch": batch})
                self._process = self._start()
        else:
            rounds = len(status.get("rounds", []))
            self._crashes = self._crashes + 1 if rounds == self._rounds else 1
            self._rounds = rounds
            LOG.warning("Broke off with code %s (time %s)", code, self._crashes)
            if self._crashes >= TRIES:
                self.outcome = {"step": "FAILED", "problem": f"Huấn luyện bị ngắt {TRIES} lần liên tiếp ở cùng một chỗ nên đã dừng. "
                                                             "Xem nhật ký của container training-worker để biết lý do."}
            else:
                self._process = self._start()

    def report(self) -> dict:
        status = self.status()
        told = {key: status[key] for key in ("step", "rounds", "share", "speed", "batch") if status.get(key) is not None}
        return {"training": self.id, "step": "PREPARING", **told, **(self.outcome or {})}


class Worker:
    def __init__(self, service: httpx.Client, card: Card) -> None:
        self.service, self.card, self.hand = service, card, None

    def turn(self) -> None:
        if self.hand:
            self.hand.look()
        try:
            answer = self.service.post("/internal/trainings/turn", json={
                "card": self.card.name(), **(self.hand.report() if self.hand else {"step": "IDLE"})})
            answer.raise_for_status()
            answer = answer.json()
        except (httpx.HTTPError, ValueError) as exc:
            LOG.warning("ModelService does not answer (%s); going on meanwhile", type(exc).__name__)
            return
        if self.hand:
            if answer["do"] == "DROP" or answer["do"] == "WAIT" and self.hand.outcome:
                self.hand.kill()
                self.hand = None
            elif not self.hand.outcome:
                self.hand.pause(answer["do"] == "PAUSE")
                self.hand.hold(answer["hold"])
        elif answer["do"] == "WORK":
            self.hand = Learning(answer["work"])
        self.tidy(answer["keep"])

    def tidy(self, keep: list[str]) -> None:
        for folder in WORK.glob("training-*"):
            if folder.name not in keep and not (self.hand and self.hand.id == folder.name):
                shutil.rmtree(folder, ignore_errors=True)

    def run(self) -> None:
        while True:
            self.turn()
            time.sleep(EVERY_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    WORK.mkdir(parents=True, exist_ok=True)
    service = httpx.Client(base_url=os.environ["MODEL_SERVICE_URL"], timeout=30,
                           headers={"X-Internal-Key": os.environ["INTERNAL_API_KEY"]})
    worker = Worker(service, Card())
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    LOG.info("Graphics card: %s", worker.card.name() or "none, so there will be no training here")
    try:
        worker.run()
    finally:
        if worker.hand:
            worker.hand.kill()


if __name__ == "__main__":
    main()
