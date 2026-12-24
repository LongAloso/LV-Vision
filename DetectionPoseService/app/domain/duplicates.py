"""Drop extra boxes the pose model draws on a person it has already found.

The model sometimes returns a tall box (down to the feet) and a shorter one for the same
person. They overlap too little for its own filter, but their joints are in the same
places, while joints of two people sitting shoulder to shoulder are not.
"""

import math
from collections.abc import Sequence
from statistics import median


Joints = Sequence[Sequence[float]]  # [x, y] per joint, [0, 0] when hidden

# Typical distance between matching joints, as a share of body length (the box's longer side). Measured on a real
# camera: 0.11 or less for one person, 0.38 or more for two.
SAME_PERSON_GAP = 0.15
MIN_SHARED_JOINTS = 5


def one_box_per_person(boxes: Sequence[tuple[Joints, float, float]]) -> list[int]:
    """Take (joints, body length, score) and return the positions to keep, in their old order."""
    kept: list[int] = []
    for index in sorted(range(len(boxes)), key=lambda item: boxes[item][2], reverse=True):
        if not any(_same_person(boxes[index], boxes[other]) for other in kept):
            kept.append(index)
    return sorted(kept)


def _same_person(first: tuple[Joints, float, float], second: tuple[Joints, float, float]) -> bool:
    gaps = [math.dist(a, b) for a, b in zip(first[0], second[0]) if any(a) and any(b)]
    return (len(gaps) >= MIN_SHARED_JOINTS
            and median(gaps) <= SAME_PERSON_GAP * min(first[1], second[1]))
