"""How many falls are caught, and how many false alarms, on public clips in eval-data/.

    python scripts/measure_falls.py SET --people 1 2 [--part 0/2] [-v]

SET is gmdcsa24 or caucafall. The real worker, tracker, rules and model are used. What the model sees
in each frame is kept in eval-data/SET/poses-10.jsonl, so only the first run of a person is slow.
The clips stop right after the fall, so the last frame is repeated for 4 s, as if the person stayed down.

People used to choose the rules cannot judge them. In caucafall, 1-5 are for choosing and 6-10 are
the exam: run those once, when the rules are final.
"""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.application import detection_pipeline  # noqa: E402
from app.inference.detector import PoseDetector  # noqa: E402
from app.inference.model_loader import PoseModel  # noqa: E402
from app.streaming.latest_frame import Frame  # noqa: E402
from app.streaming.reader import StreamWorker  # noqa: E402

FPS = 10
STAYS_DOWN_SECONDS = 4
START = 1_800_000_000.0
EVERYWHERE = [[0, 0], [9999, 0], [9999, 9999], [0, 9999]]
FALL = {"id": "f", "zoneId": "f", "behaviorCode": "FALL", "behaviorVersion": "v1", "zonePolygon": EVERYWHERE}


def clips(name: str) -> dict[str, tuple[Path, int, str]]:
    """Clip name -> file, person, and "fall", "fall on bed" or "daily life"."""
    root = ROOT / "eval-data" / name
    if name == "caucafall":
        found = ((path, re.fullmatch(r"(\w+?)S(\d+)", path.stem)) for path in sorted(root.glob("*.avi")))
        return {path.name: (path, int(match[2]), "fall" if match[1].startswith("Fall") else "daily life")
                for path, match in found}
    root /= "data"
    result = {}
    for table in sorted(root.glob("Subject */*.csv")):
        for row in csv.reader(table.open(encoding="utf-8-sig")):
            if len(row) < 5 or not re.match(r"\s*\d+\.mp4", row[0]):
                continue
            path, text = table.with_suffix("") / row[0].strip(), row[4].lower()
            on_bed = "bed" in re.sub(r"from (sitting on )?(the )?bed", "", text) and not re.search("floor|ground", text)
            result[path.relative_to(root).as_posix()] = (
                path, int(table.parent.name[-1]),
                "daily life" if table.stem != "Fall" else "fall on bed" if on_bed else "fall")
    return result


def look(path: Path, model: PoseModel) -> list[dict]:
    capture, rows, index = cv2.VideoCapture(str(path)), [], 0
    rate, due = capture.get(cv2.CAP_PROP_FPS) or 30, 0.0
    while capture.grab():
        now, index = index / rate, index + 1
        if now + 1e-6 < due:
            continue
        due += 1 / FPS
        seen = model.predict(capture.retrieve()[1], 0.1)
        rows.append({"t": round(now, 2), "p": [
            {"c": round(score, 3), "b": [round(value) for value in box],
             "k": [[round(x), round(y), round(sure, 2)] for x, y, sure in joints]}
            for score, box, joints in zip(seen.boxes.conf.tolist(), seen.boxes.xyxy.tolist(),
                                          seen.keypoints.data.tolist())]})
    return rows


class Detector(PoseDetector):
    """The normal look comes from the notes; a close-up is really taken from the clip."""

    def __init__(self, model: PoseModel, path: Path) -> None:
        super().__init__(model)
        self.path, self.row, self.close_ups = path, {}, 0

    def infer(self, _frame, *_args, min_confidence: float = 0.4, **_):
        people = [item for item in self.row["p"] if item["c"] >= min_confidence]
        if not people:
            return []
        array = lambda key: SimpleNamespace(cpu=lambda: SimpleNamespace(  # noqa: E731
            numpy=lambda: np.array([item[key] for item in people], dtype=float)))
        return self._read(SimpleNamespace(boxes=SimpleNamespace(xyxy=array("b"), conf=array("c")),
                                          keypoints=SimpleNamespace(data=array("k"))), None, None)

    def find_lying(self, _frame, box, clockwise):
        self.close_ups += 1
        capture = cv2.VideoCapture(str(self.path))
        capture.set(cv2.CAP_PROP_POS_MSEC, self.row["t"] * 1000)
        ok, image = capture.read()
        return super().find_lying(image, box, clockwise) if ok else None


def alerts(path: Path, rows: list[dict], model: PoseModel) -> tuple[list[float], int]:
    sent, detector = [], Detector(model, path)
    worker = StreamWorker("measure", {"rtspUrl": "x"}, detector, mock.Mock())
    worker._update_preview = lambda *_: None
    blank = np.zeros((4, 4, 3), np.uint8)
    last = rows[-1]["t"]
    with mock.patch.object(detection_pipeline, "publish_behavior", sent.append), \
            mock.patch.object(detection_pipeline, "save_snapshot", lambda *_, **__: "/x.jpg"):
        for step in range(len(rows) + STAYS_DOWN_SECONDS * FPS):
            detector.row = rows[min(step, len(rows) - 1)]
            now = detector.row["t"] if step < len(rows) else last + (step - len(rows) + 1) / FPS
            worker._analyze(Frame(blank, START + now), [FALL])
    return [round(event.detectedAt.timestamp() - START, 1) for event in sent], detector.close_ups


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("set", choices=("gmdcsa24", "caucafall"))
    options.add_argument("--people", type=int, nargs="+", required=True)
    options.add_argument("--part", default="0/1", help="run a share of the clips, for several runs side by side")
    options.add_argument("-v", action="store_true", help="name the clips that went wrong")
    chosen = options.parse_args()
    part, parts = map(int, chosen.part.split("/"))
    notes = ROOT / "eval-data" / chosen.set / f"poses-{FPS}.jsonl"
    known = defaultdict(list)
    if notes.exists():
        for line in notes.open(encoding="utf-8"):
            row = json.loads(line)
            known[row["f"]].append(row)
    model, tally = PoseModel(), defaultdict(list)
    mine = [(name, *item) for name, item in sorted(clips(chosen.set).items()) if item[1] in chosen.people]
    for name, path, _, kind in mine[part::parts]:
        if name not in known:
            known[name] = look(path, model)
            with notes.open("a", encoding="utf-8") as file:
                file.write("".join(json.dumps({"f": name, **row}) + "\n" for row in known[name]))
        tally[kind].append((name, *alerts(path, known[name], model)))
    for kind, results in sorted(tally.items()):
        print(f"{kind:12} clips {len(results):3}  with an alert {sum(bool(sent) for _, sent, _ in results):3}"
              f"  more than one {sum(len(sent) > 1 for _, sent, _ in results):2}"
              f"  close-ups {sum(count for *_, count in results)}")
        if chosen.v:
            for name, sent, _ in results:
                if bool(sent) != (kind == "fall") and kind != "fall on bed":
                    print("   ", name, sent)


if __name__ == "__main__":
    main()
