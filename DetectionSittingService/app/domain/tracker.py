"""Give each person in one camera a stable number from frame to frame.

Follows ByteTrack's idea of two passes: confident boxes are matched first, then weak
boxes may only continue a person who is already known. Matching uses the position
predicted from the person's speed, because at 5 fps a walking person's box barely
overlaps the previous one.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass


Box = Sequence[float]  # x, y, width, height

MIN_IOU = 0.2
# A box lying inside the other one: part of the body was hidden, or came back into view.
MIN_PART_IOU = 0.25
MIN_PART_INSIDE = 0.8
MAX_SIZE_RATIO = 2.0
# Fastest movement accepted, in body lengths per second (about 3 m/s for an adult).
MAX_SPEED = 1.8
JITTER = 0.15
MAX_REACH = 1.0
MAX_PREDICT_SECONDS = 1.0


def _shared(first: Box, second: Box) -> float:
    width = min(first[0] + first[2], second[0] + second[2]) - max(first[0], second[0])
    height = min(first[1] + first[3], second[1] + second[3]) - max(first[1], second[1])
    return width * height if width > 0 and height > 0 else 0.0


def iou(first: Box, second: Box) -> float:
    shared = _shared(first, second)
    return shared / (first[2] * first[3] + second[2] * second[3] - shared) if shared else 0.0


def _inside(first: Box, second: Box) -> float:
    """How much of the smaller box lies in the other one."""
    shared = _shared(first, second)
    return shared / min(first[2] * first[3], second[2] * second[3]) if shared else 0.0


@dataclass
class _Track:
    id: int
    box: list[float]
    seen_at: float
    velocity: tuple[float, float] | None = None

    def predicted(self, now: float) -> list[float]:
        ahead = min(now - self.seen_at, MAX_PREDICT_SECONDS)
        vx, vy = self.velocity or (0.0, 0.0)
        return [self.box[0] + vx * ahead, self.box[1] + vy * ahead, self.box[2], self.box[3]]

    def similarity(self, box: Box, now: float) -> float:
        """0 means "cannot be the same person"; any overlap beats distance alone."""
        expected = self.predicted(now)
        overlap = iou(expected, box)
        if overlap >= MIN_PART_IOU and _inside(expected, box) >= MIN_PART_INSIDE:
            return overlap
        # The longer side is about body length, also for someone who just fell over.
        lengths = max(expected[2:]), max(box[2:])
        if max(lengths) > min(lengths) * MAX_SIZE_RATIO:
            return 0.0
        if overlap >= MIN_IOU:
            return overlap
        distance = math.hypot(expected[0] + expected[2] / 2 - box[0] - box[2] / 2,
                              expected[1] + expected[3] / 2 - box[1] - box[3] / 2)
        reach = min(MAX_REACH, JITTER + MAX_SPEED * (now - self.seen_at)) * max(lengths)
        return MIN_IOU * (1 - distance / reach) if distance < reach else 0.0

    def move_to(self, box: Box, now: float) -> None:
        elapsed = now - self.seen_at
        if elapsed > 0:
            measured = ((box[0] + box[2] / 2 - self.box[0] - self.box[2] / 2) / elapsed,
                        (box[1] + box[3] / 2 - self.box[1] - self.box[3] / 2) / elapsed)
            self.velocity = measured if self.velocity is None else (
                (self.velocity[0] + measured[0]) / 2, (self.velocity[1] + measured[1]) / 2)
        self.box, self.seen_at = list(box), now


class PersonTracker:
    """One instance per camera; `now` is the time the frame was read, in seconds."""

    def __init__(self, new_score: float = 0.5, strong_score: float = 0.4,
                 max_lost_seconds: float = 3.0) -> None:
        self.new_score = new_score
        self.strong_score = strong_score
        self.max_lost_seconds = max_lost_seconds
        self._tracks: list[_Track] = []
        self._next_id = 1

    def update(self, detections: Sequence[tuple[Box, float]], now: float) -> list[int | None]:
        """Return a person number for each (box, score), or None when it is not trusted yet."""
        self._tracks = [track for track in self._tracks if now - track.seen_at <= self.max_lost_seconds]
        result: list[int | None] = [None] * len(detections)
        usable = [index for index, (box, _) in enumerate(detections) if box[2] > 0 and box[3] > 0]
        strong = [index for index in usable if detections[index][1] >= self.strong_score]
        weak = [index for index in usable if detections[index][1] < self.strong_score]
        free = list(self._tracks)
        for group in (strong, weak):
            pairs = sorted(((track.similarity(detections[index][0], now), index, track)
                            for index in group for track in free),
                           key=lambda pair: pair[0], reverse=True)
            for similarity, index, track in pairs:
                if similarity <= 0:
                    break
                if result[index] is None and track in free:
                    free.remove(track)
                    track.move_to(detections[index][0], now)
                    result[index] = track.id
        for index in strong:
            box, score = detections[index]
            if result[index] is None and score >= self.new_score:
                self._tracks.append(_Track(self._next_id, list(box), now))
                result[index] = self._next_id
                self._next_id += 1
        return result
