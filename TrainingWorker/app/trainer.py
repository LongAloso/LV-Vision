"""Ultralytics' trainer, made safe to break off and to go on.

Version 8.3.253 rounds the state of its optimizer to 16 bits when it saves. A third of the numbers become zero that way, and
after going on from such a file the model finds nothing any more (docs: plans/pending/quan-ly-model-va-huan-luyen.md, phase 3).
"""

import os
import shutil
from pathlib import Path

import torch
import ultralytics.data.utils as data
import ultralytics.engine.trainer as engine
from ultralytics.models.yolo.detect import DetectionTrainer

if not hasattr(engine, "convert_optimizer_state_dict_to_fp16") or not hasattr(data, "check_font"):
    raise RuntimeError("Another version of Ultralytics: check again how it saves, and what it downloads, before using it")
engine.convert_optimizer_state_dict_to_fp16 = lambda state: state
data.check_font = lambda *_: None  # for names like "Điện thoại" it would download a font, for drawings nobody asked for


def copy(source: Path, target: Path) -> None:
    partial = target.with_suffix(".part")
    shutil.copyfile(source, partial)
    os.replace(partial, target)


class Trainer(DetectionTrainer):
    def save_model(self) -> None:
        """last.pt is written in place: whoever breaks off in that moment still has the round before."""
        if self.last.exists():
            copy(self.last, self.last.with_name("before.pt"))
        super().save_model()


def rounds_in(path: Path) -> int | None:
    """0 without a usable file, None when that training had come to its end."""
    try:
        saved = torch.load(path, map_location="cpu", weights_only=False)  # our own file
    except Exception:
        return 0
    return saved["epoch"] + 1 if saved.get("optimizer") else None


def repair(weights: Path, wanted: int) -> int | None:
    """After breaking off: how many rounds last.pt holds, None if there is nothing left to learn."""
    last, before, best = (weights / f"{name}.pt" for name in ("last", "before", "best"))
    done = rounds_in(last)
    if done == 0 and rounds_in(before):
        copy(before, last)
        done = rounds_in(last)
    if done != 0 and rounds_in(best) == 0:  # it was being written, so it is the same as the last one
        copy(last, best)
    return None if done is not None and done >= wanted else done
