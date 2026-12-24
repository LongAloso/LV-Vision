"""Build step: convert the pose model for OpenVINO, which is several times lighter on a CPU.

The build stops when the converted model does not see the same people as the original.
"""

import sys

import numpy as np
from ultralytics import YOLO
from ultralytics.utils import ASSETS

SIZE = 416  # any size works at run time (dynamic); keep MODEL_IMGSZ for the check


def people(path: str) -> np.ndarray:
    result = YOLO(path, task="pose").predict(ASSETS / "bus.jpg", imgsz=SIZE, device="cpu", verbose=False)[0]
    return result.keypoints.data.numpy()


if __name__ == "__main__":
    source = sys.argv[1]
    converted = YOLO(source).export(format="openvino", imgsz=SIZE, dynamic=True)
    before, after = people(source), people(converted)
    if len(before) == 0 or before.shape != after.shape or np.abs(before - after).max() > 1:
        sys.exit(f"The converted model differs from the original: {before.shape} and {after.shape}")
    print(f"{converted}: same {len(after)} people as the original")
