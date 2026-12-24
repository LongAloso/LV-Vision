"""Tiny ONNX files for the tests, written by hand so that the tests need no training library.

Each answers with the same boxes whatever the picture shows. Only what the tests need of
https://github.com/onnx/onnx/blob/main/onnx/onnx.proto is written.
"""

import struct


def number(value: int) -> bytes:
    parts = bytearray()
    while value > 127:
        parts.append(value & 127 | 128)
        value >>= 7
    return bytes([*parts, value])


def field(index: int, value: int | str | bytes) -> bytes:
    if isinstance(value, int):
        return number(index << 3) + number(value)
    raw = value.encode() if isinstance(value, str) else value
    return number(index << 3 | 2) + number(len(raw)) + raw


def tensor_type(name: str, shape: list[int], kind: int = 1) -> bytes:
    sides = b"".join(field(1, field(1, side)) for side in shape)
    return field(1, name) + field(2, field(1, field(1, kind) + field(2, sides)))


def yolo(boxes: list[list[float]], names="{0: 'phone', 1: 'book'}", task="detect", size=64, extra: dict | None = None,
         marker: str = "") -> bytes:
    """`boxes`: center x, center y, width, height and one score per class, in points of the model's own picture."""
    rows = len(boxes[0])
    raw = struct.pack(f"<{rows * len(boxes)}f", *(box[row] for row in range(rows) for box in boxes))
    values = b"".join(field(1, side) for side in (1, rows, len(boxes))) + field(2, 1) + field(9, raw)
    # The answer is the constant, plus nothing times the picture: a graph has to use its input.
    zero = field(2, 1) + field(9, struct.pack("<f", 0.0))
    nodes = [
        field(2, "constant") + field(4, "Constant") + field(5, field(1, "value") + field(5, values) + field(20, 4)),
        field(2, "zero") + field(4, "Constant") + field(5, field(1, "value") + field(5, zero) + field(20, 4)),
        field(1, "images") + field(2, "mean") + field(4, "ReduceMean") + field(5, field(1, "keepdims") + field(3, 0) + field(20, 2)),
        field(1, "mean") + field(1, "zero") + field(2, "nothing") + field(4, "Mul"),
        field(1, "constant") + field(1, "nothing") + field(2, "output0") + field(4, "Add"),
    ]
    graph = b"".join(field(1, node) for node in nodes) + field(2, "g" + marker)
    graph += field(11, tensor_type("images", [1, 3, size, size])) + field(12, tensor_type("output0", [1, rows, len(boxes)]))
    about = {"names": names, "task": task, "imgsz": f"[{size}, {size}]", **(extra or {})}
    return (field(1, 8) + field(7, graph) + field(8, field(1, "") + field(2, 13))
            + b"".join(field(14, field(1, key) + field(2, value)) for key, value in about.items()))
