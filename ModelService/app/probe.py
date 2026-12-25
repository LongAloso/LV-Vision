"""Open a model file and describe or run it. Started as its own process by files.probe:

    python -m app.probe inspect MODEL
    python -m app.probe detect MODEL IMAGE CONFIDENCE
    python -m app.probe many MODEL CONFIDENCE IMAGE...     (one line of answer per picture)
"""

import ast
import json
import os
import sys
import time

import numpy as np
import onnxruntime
from PIL import Image, ImageOps

MEMORY_BYTES = 6 * 1024 ** 3  # address space, of which the runtime reserves far more than it uses
CPU_SECONDS = 120
MAX_PIXELS = 50_000_000
SAME_THING = 0.7  # overlap from which two boxes are one thing
MAX_BOXES = 100
WRONG_KIND = "Model này không phải loại tìm đồ vật bằng khung chữ nhật xuất từ YOLO. Hãy xuất lại với task detect, định dạng ONNX."


class Refused(Exception):
    pass


class Model:
    def __init__(self, path: str) -> None:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads, options.inter_op_num_threads, options.log_severity_level = 2, 1, 4
        try:
            with open(path, "rb") as file:
                # From memory, so the file cannot name other files to load its weights from.
                self.session = onnxruntime.InferenceSession(file.read(), options, providers=["CPUExecutionProvider"])
        except Exception as exc:
            raise Refused("Không đọc được file. Chỉ nhận model ONNX (đuôi .onnx), không nhận .pt.") from exc
        about = self.session.get_modelmeta().custom_metadata_map
        inputs = self.session.get_inputs()
        try:
            names = ast.literal_eval(about["names"][:100_000])
            self.names = [str(names[index])[:80] for index in range(len(names))]
            size = ast.literal_eval(about.get("imgsz", "[640, 640]"))
        except (KeyError, ValueError, SyntaxError, TypeError, MemoryError, RecursionError) as exc:
            raise Refused(WRONG_KIND) from exc
        if (about.get("task") != "detect" or not self.names or len(inputs) != 1 or inputs[0].type != "tensor(float)"
                or len(inputs[0].shape) != 4 or inputs[0].shape[1] != 3):
            raise Refused(WRONG_KIND)
        sides = [side if isinstance(side, int) else fallback for side, fallback in zip(inputs[0].shape[2:], size)]
        if len(sides) != 2 or not all(isinstance(side, int) and 32 <= side <= 1920 for side in sides):
            raise Refused("Cỡ ảnh của model phải từ 32 đến 1920 điểm mỗi cạnh.")
        self.height, self.width = sides

    def run(self, picture: np.ndarray) -> np.ndarray:
        """One row per candidate: center x, center y, width, height, then one score per class."""
        try:
            found = self.session.run(None, {self.session.get_inputs()[0].name: picture})[0]
        except Exception as exc:
            raise Refused("Model bị lỗi khi chạy thử.") from exc
        if found.ndim != 3 or found.shape[:2] != (1, 4 + len(self.names)) or not np.isfinite(found).all():
            raise Refused(WRONG_KIND)
        return found[0].T


def inspect(path: str) -> dict:
    model = Model(path)
    model.run(np.full((1, 3, model.height, model.width), 0.5, np.float32))
    return {"classes": model.names, "width": model.width, "height": model.height}


def separate(boxes: np.ndarray, scores: np.ndarray, kinds: np.ndarray) -> list[int]:
    """Indexes of the best box of each thing."""
    area, kept = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]), []
    order = np.argsort(-scores)
    while len(order) and len(kept) < MAX_BOXES:
        best, rest = order[0], order[1:]
        kept.append(int(best))
        overlap = (np.minimum(boxes[best, 2:], boxes[rest, 2:]) - np.maximum(boxes[best, :2], boxes[rest, :2])).clip(0).prod(1)
        same = (overlap / (area[best] + area[rest] - overlap + 1e-9) > SAME_THING) & (kinds[rest] == kinds[best])
        order = rest[~same]
    return kept


def detect(model: Model, image_path: str, confidence: float) -> dict:
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(image_path, formats=("JPEG", "PNG", "WEBP")) as opened:
            if opened.width * opened.height > MAX_PIXELS:
                raise Refused("Ảnh quá lớn. Hãy dùng ảnh dưới 50 triệu điểm.")
            # As people see it: phones store the turn beside the picture.
            image = ImageOps.exif_transpose(opened).convert("RGB")
    except Refused:
        raise
    except Exception as exc:
        raise Refused("Không đọc được ảnh. Hãy dùng ảnh JPG, PNG hoặc WebP.") from exc
    scale = min(model.width / image.width, model.height / image.height)
    inner = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    left, top = (model.width - inner[0]) // 2, (model.height - inner[1]) // 2
    canvas = Image.new("RGB", (model.width, model.height), (114, 114, 114))
    canvas.paste(image.resize(inner, Image.Resampling.BILINEAR), (left, top))
    picture = (np.asarray(canvas, np.float32) / 255).transpose(2, 0, 1)[None]
    started = time.perf_counter()
    rows = model.run(np.ascontiguousarray(picture))
    took = (time.perf_counter() - started) * 1000
    scores, kinds = rows[:, 4:].max(1), rows[:, 4:].argmax(1)
    sure = scores >= confidence
    rows, scores, kinds = rows[sure], scores[sure], kinds[sure]
    corners = np.concatenate([rows[:, :2] - rows[:, 2:4] / 2, rows[:, :2] + rows[:, 2:4] / 2], 1)
    corners = (corners - [left, top, left, top]) / scale
    corners = corners.clip(0, [image.width, image.height, image.width, image.height])
    inside = (corners[:, 2:] > corners[:, :2]).all(1)  # not in the grey border around the picture
    corners, scores, kinds = corners[inside], scores[inside], kinds[inside]
    return {"width": image.width, "height": image.height, "ms": round(took, 1), "boxes": [
        {"name": model.names[kinds[index]], "confidence": round(float(scores[index]), 3),
         "box": [round(float(value), 1) for value in corners[index]]}
        for index in separate(corners, scores, kinds)]}


def main(arguments: list[str]) -> dict:
    try:
        match arguments:
            case ["inspect", path]:
                return inspect(path)
            case ["detect", path, image, confidence]:
                return detect(Model(path), image, float(confidence))
            case ["many", path, confidence, *images]:
                model = Model(path)
                for image in images:
                    started = time.monotonic()
                    print(json.dumps(detect(model, image, float(confidence))), flush=True)
                    # Rest as long as it worked: at full speed the cameras on the same machine lose pictures.
                    time.sleep(time.monotonic() - started)
                return {}
    except Refused as exc:
        return {"refused": str(exc)}
    raise SystemExit(__doc__)


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
        many = len(sys.argv) - 4 if sys.argv[1:2] == ["many"] else 0
        resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS * (1 + many),) * 2)
        if many:
            os.nice(19)  # the cameras come first
    print(json.dumps(main(sys.argv[1:])))
