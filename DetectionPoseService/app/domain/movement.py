"""Remember how each person moved: did they fall, are they lying still, did they ever move at all?

One picture of someone on the floor looks the same after a fall and after lying down to rest.
The difference is how fast the shoulders came down, measured in that person's own torso lengths
so that it does not depend on the distance to the camera.
"""

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import median


Joints = Sequence[Sequence[float]]  # [x, y] per joint, [0, 0] when hidden

FALL_SECONDS = 2.0
MIN_FALL_DROP = 1.2
# Someone on their back with the feet towards the camera looks seated, but much lower than
# anyone sitting on the floor (about half of their standing height).
MAX_DOWN_HEIGHT = 0.42
# Folded up on the floor with the head towards the camera: neither flat nor seated, but wider than
# high, clearly lower than when standing, and down much faster than anyone kneels.
MAX_FOLDED_HEIGHT = 0.6
MIN_FOLDED_DROP = 2.0
# Someone who fell stays about as low as they landed; doing push-ups they rise again and again.
MAX_FOLDED_RISE = 1.2
UP_AGAIN_SECONDS = 1.0
FORGET_SECONDS = 30.0
STILL_WINDOW = 1.0
MAX_STILL_SHIFT = 0.1
# Someone has moved once their box is this far from where it was first seen, in body lengths.
# The middle of a few pictures is compared: the box of a thing standing still jumps now and then.
MIN_MOVED = 0.25
MOVED_PICTURES = 5


@dataclass(frozen=True)
class Movement:
    fallen: bool = False  # came down fast and is still down
    still: bool = False
    moved: bool = False  # at any time since they were first seen; things never do
    came_down: bool = False  # fast, a moment ago; perhaps only to sit down


@dataclass
class _Person:
    seen_at: float
    # (time, height of the shoulders in the picture)
    shoulders: deque[tuple[float, float]] = field(default_factory=deque)
    torsos: deque[float] = field(default_factory=lambda: deque(maxlen=25))
    heights: deque[float] = field(default_factory=lambda: deque(maxlen=25))
    poses: deque[tuple[float, Joints]] = field(default_factory=deque)
    up_since: float | None = None
    fallen: bool = False
    lowest: float = math.inf  # height in the picture since they fell
    first_centers: list[tuple[float, float]] = field(default_factory=list)
    centers: deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=MOVED_PICTURES))
    moved: bool = False


class Movements:
    """One instance per camera; `now` is the time the frame was read, in seconds."""

    def __init__(self) -> None:
        self._people: dict[int, _Person] = {}

    def update(self, track_id: int | None, posture: str, joints: Joints, box: Sequence[float],
               now: float) -> Movement:
        """`box` is x, y, width and height of the person, in pixels."""
        size = box[2], box[3]
        self._people = {key: person for key, person in self._people.items()
                        if now - person.seen_at <= FORGET_SECONDS}
        if track_id is None:
            return Movement()
        person = self._people.setdefault(track_id, _Person(now))
        person.seen_at = now
        self._remember(person, posture, joints, size, now)
        person.moved = person.moved or self._left_its_place(person, box)
        down = posture == "LYING" or self._low(person, posture, size) or self._folded(person, posture, size)
        if down:
            person.up_since = None
            person.fallen = person.fallen or self._dropped(person)
            person.lowest = min(person.lowest, size[1]) if person.fallen else math.inf
        elif posture != "UNKNOWN":
            person.up_since = now if person.up_since is None else person.up_since
            if now - person.up_since >= UP_AGAIN_SECONDS:
                person.fallen = False
        return Movement(person.fallen and down, self._still(person, max(size)), person.moved, self._dropped(person))

    def found_on_the_floor(self, track_id: int) -> None:
        """Someone who came down fast went out of view and was found lying there."""
        if track_id in self._people:
            self._people[track_id].fallen = True

    def renumber(self, old: int, new: int) -> None:
        """The tracker gave someone a new number: they keep their memory, also when that number
        was already in use for a moment for a second box around the same person."""
        if old in self._people:
            self._people[new] = self._people.pop(old)

    def _low(self, person: _Person, posture: str, size: tuple[float, float]) -> bool:
        return (posture != "UNKNOWN" and bool(person.heights)
                and size[1] <= MAX_DOWN_HEIGHT * median(person.heights))

    def _folded(self, person: _Person, posture: str, size: tuple[float, float]) -> bool:
        width, height = size
        if (posture == "UNKNOWN" or not person.heights or width <= height
                or height > MAX_FOLDED_HEIGHT * median(person.heights)):
            return False
        return (height <= MAX_FOLDED_RISE * person.lowest if person.fallen
                else self._dropped(person, MIN_FOLDED_DROP))

    def _remember(self, person: _Person, posture: str, joints: Joints, size: tuple[float, float],
                  now: float) -> None:
        shoulder, hip = _middle(joints, 5, 6), _middle(joints, 11, 12)
        if shoulder:
            person.shoulders.append((now, shoulder[1]))
            if hip and posture in ("OTHER", "SITTING"):
                person.torsos.append(math.dist(shoulder, hip))
        if posture == "OTHER" and size[1] > 1.5 * size[0]:
            person.heights.append(size[1])
        while person.shoulders and now - person.shoulders[0][0] > FALL_SECONDS:
            person.shoulders.popleft()
        person.poses.append((now, joints))
        while now - person.poses[0][0] > 2 * STILL_WINDOW:
            person.poses.popleft()

    def _left_its_place(self, person: _Person, box: Sequence[float]) -> bool:
        center = box[0] + box[2] / 2, box[1] + box[3] / 2
        if len(person.first_centers) < MOVED_PICTURES:
            person.first_centers.append(center)
            return False
        person.centers.append(center)
        if len(person.centers) < MOVED_PICTURES:
            return False
        before, now = ([median(axis) for axis in zip(*places)] for places in (person.first_centers, person.centers))
        return math.dist(before, now) >= MIN_MOVED * max(box[2:])

    def _dropped(self, person: _Person, torsos: float = MIN_FALL_DROP) -> bool:
        if not person.shoulders or not person.torsos:
            return False
        highest = min(y for _, y in person.shoulders)
        return person.shoulders[-1][1] - highest >= torsos * median(person.torsos)

    def _still(self, person: _Person, length: float) -> bool:
        now, joints = person.poses[-1]
        before = next((old for at, old in reversed(person.poses) if now - at >= STILL_WINDOW - 1e-6), None)
        if before is None:
            return False
        shifts = [math.dist(a, b) for a, b in zip(before, joints) if any(a) and any(b)]
        return bool(shifts) and median(shifts) <= MAX_STILL_SHIFT * length


def _middle(joints: Joints, *indexes: int) -> tuple[float, float] | None:
    seen = [joints[index] for index in indexes if any(joints[index])]
    return (sum(x for x, _ in seen) / len(seen), sum(y for _, y in seen) / len(seen)) if seen else None
