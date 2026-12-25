"""Does one training from beginning to end: fetch the pictures, learn, turn the result into ONNX, send it.

    python -m app.child FOLDER

What is already done is not done again, so it can be killed and started again at any moment.
"""

import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

import httpx

from app.main import NO_MEMORY, PAUSED, TOLD, read, write

FIRST = Path(os.getenv("FIRST_MODEL", "/models/yolo11s.pt"))
HELPERS = 2  # that prepare pictures: more were no faster on a GTX 1650, and took the processor from the cameras
KEEP_FREE_BYTES = 5 * 1024 ** 3
NAME = re.compile(r"(images/(train|val)/[0-9a-f]{20}\.jpg|labels/(train|val)/[0-9a-f]{20}\.txt)")


class Told(Exception):
    """Trying again would not help; people get to read this."""


class Status:
    def __init__(self, folder: Path) -> None:
        self.path, self.folder = folder / "status.json", folder
        self.all = {"rounds": [], **read(self.path), "problem": None}
        self._written = 0.0

    def say(self, now: bool = True, **what) -> None:
        self.all.update(what, beat=time.time())
        if now or time.monotonic() - self._written > 2:
            self._written = time.monotonic()
            write(self.path, self.all)

    def leave_if_pausing(self) -> None:
        if (self.folder / "pause").exists():
            sys.exit(PAUSED)


def service() -> httpx.Client:
    return httpx.Client(base_url=os.environ["MODEL_SERVICE_URL"], headers={"X-Internal-Key": os.environ["INTERNAL_API_KEY"]},
                        timeout=httpx.Timeout(300, connect=20))


def patiently(status: Status, step: str, what):
    """ModelService may be restarting: wait for it as long as it takes."""
    while True:
        status.say(step=step)
        status.leave_if_pausing()
        try:
            return what()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                raise Told(f"ModelService không nhận: {exc.response.text[:300]}") from exc
            print("ModelService does not answer; trying again", type(exc).__name__, flush=True)
            time.sleep(10)


def fetch(folder: Path, order: dict, status: Status) -> None:
    ready, data = folder / "fetched", folder / "data"
    if ready.exists():
        return
    if shutil.disk_usage(folder).free < KEEP_FREE_BYTES:
        raise Told("Ổ đĩa của máy huấn luyện sắp đầy.")

    def download() -> None:
        with service() as client, client.stream("GET", f"/internal/trainings/{order['id']}/pictures") as answer:
            if answer.is_error:
                answer.read()  # the reason, while the connection is open
            answer.raise_for_status()
            with (folder / "pictures.zip").open("wb") as file:
                for chunk in answer.iter_bytes(1024 ** 2):
                    file.write(chunk)
                    status.say(now=False)
                    status.leave_if_pausing()
    patiently(status, "PREPARING", download)
    shutil.rmtree(data, ignore_errors=True)
    with zipfile.ZipFile(folder / "pictures.zip") as archive:
        for name in archive.namelist():
            if not NAME.fullmatch(name):
                raise Told("Gói ảnh có tệp lạ.")
            archive.extract(name, data)
            status.say(now=False)
    (folder / "pictures.zip").unlink()
    ready.touch()


def learn(folder: Path, order: dict, status: Status) -> Path:
    """The finished weights."""
    learned, weights = folder / "learned", folder / "run" / "weights"
    if learned.exists():
        return weights / "best.pt"
    import torch
    import yaml
    from app.trainer import Trainer, repair
    from ultralytics import YOLO

    names = dict(enumerate(order["classes"]))
    (folder / "data.yaml").write_text(yaml.safe_dump({
        "path": str(folder / "data"), "train": "images/train", "val": "images/val", "names": names}, allow_unicode=True), encoding="utf-8")
    done = repair(weights, order["rounds"])  # rounds that are safely kept
    if done is None:
        learned.touch()
        return weights / "best.pt"
    status.say(step="LEARNING", rounds=status.all["rounds"][:done], share=0)
    free = torch.cuda.mem_get_info()[0] / 1024 ** 3
    each = 0.17 * (order["size"] / 416) ** 2  # GB per picture, measured
    batch = max(2, min(16, int((free * 0.9 - 0.7) / each), read(folder / "limit.json").get("batch", 16)))
    clock = {"last": time.monotonic(), "spent": 0.0, "seen": 0}

    def tick() -> None:
        """Long gaps are not work: it was held, or the computer slept."""
        now = time.monotonic()
        clock["spent"] += min(now - clock["last"], 20)
        clock["last"] = now

    def round_begins(_) -> None:
        clock.update(last=time.monotonic(), spent=0.0, seen=0)

    def batch_done(trainer) -> None:
        tick()
        clock["seen"] += 1
        status.say(now=False, share=min(1, clock["seen"] / len(trainer.train_loader)), batch=trainer.batch_size,
                   speed=round(clock["seen"] * trainer.batch_size / max(clock["spent"], .001), 1))

    def round_done(trainer) -> None:
        """Called after saving, and once more after the last round."""
        number = trainer.epoch + 1
        if number <= len(status.all["rounds"]):
            return
        tick()
        rounds = [*status.all["rounds"], {"round": number, "seconds": round(clock["spent"], 1),
                                          "score": round(float(trainer.metrics.get("metrics/mAP50(B)", 0)), 4)}]
        status.say(rounds=rounds, share=0)
        if number < trainer.epochs:
            status.leave_if_pausing()

    model = YOLO(weights / "last.pt" if done else FIRST)
    for event, action in (("on_train_epoch_start", round_begins), ("on_train_batch_end", batch_done), ("on_fit_epoch_end", round_done),
                          ("on_val_batch_end", lambda _: status.say(now=False))):
        model.add_callback(event, action)
    options = {"trainer": Trainer, "batch": batch, "workers": HELPERS}
    try:
        if done:
            model.train(resume=True, **options)
        else:
            shutil.rmtree(folder / "run", ignore_errors=True)
            model.train(data=str(folder / "data.yaml"), imgsz=order["size"], epochs=order["rounds"], patience=max(8, order["rounds"] // 4),
                        project=str(folder), name="run", exist_ok=True, device=0, cos_lr=True, seed=1, plots=False, verbose=False, **options)
    except RuntimeError as exc:
        if "out of memory" not in str(exc).lower():
            raise
        status.say(batch=batch)
        sys.exit(NO_MEMORY)
    learned.touch()
    return weights / "best.pt"


def convert(folder: Path, order: dict, best: Path) -> Path:
    target = folder / "best.onnx"
    if not target.exists():
        from ultralytics import YOLO
        made = YOLO(best).export(format="onnx", imgsz=order["size"], device="cpu", simplify=False, opset=17)
        os.replace(made, target)
    return target


def main(folder: Path) -> None:
    os.nice(19)  # the cameras come first
    order, status = read(folder / "order.json"), Status(folder)
    try:
        fetch(folder, order, status)
        best = learn(folder, order, status)
        status.say(step="SENDING", share=0)
        model = convert(folder, order, best)

        def send() -> None:
            with service() as client, model.open("rb") as file:
                client.post(f"/internal/trainings/{order['id']}/model", content=file).raise_for_status()
        patiently(status, "SENDING", send)
    except Told as exc:
        status.say(problem=str(exc))
        sys.exit(TOLD)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
