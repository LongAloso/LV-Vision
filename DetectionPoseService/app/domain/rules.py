"""One rule per behaviour. Every rule looks at the same people, so the AI runs once per frame."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.domain.movement import Movement
from app.domain.zone import Point, point_in_polygon


class Person(Protocol):
    posture: str
    confidence: float
    anchor: Point
    foot: Point
    movement: Movement


@dataclass(frozen=True)
class Rule:
    behavior_code: str
    template: str
    evidence_prefix: str
    # True: breaking the rule in this zone; False: clearly not; None: cannot tell from this frame.
    judge: Callable[[Person, Sequence[Point]], bool | None]
    # Extra measurements worth showing with an alert.
    measures: Callable[[Person], dict]
    # The model is much less sure about people on the floor than about people standing.
    min_confidence: float = 0.4
    # Someone who broke the rule and is then lost from view still counts for a few seconds.
    counts_when_lost: bool = False


def _sitting(person: Person, polygon: Sequence[Point]) -> bool | None:
    if person.posture == "UNKNOWN":
        return None
    return person.posture == "SITTING" and point_in_polygon(person.anchor, polygon)


SITTING = Rule("PERSON_SITTING", "POSTURE_STATE", "sitting", _sitting,
               lambda person: {"torsoAngleDeg": person.torso_angle_deg,
                               "hipKneeAngleDeg": person.hip_knee_angle_deg})
# In the dark a thing in the room may look like a person to the model for hours, scored up to 0.6.
# So whoever is not clearly a person must have moved at least once.
CLEARLY_A_PERSON = 0.7


# Position is where the feet touch the floor: someone outside may still overlap the zone on screen.
def _in_area(person: Person, polygon: Sequence[Point]) -> bool | None:
    if not point_in_polygon(person.foot, polygon):
        return False
    return True if person.movement.moved or person.confidence >= CLEARLY_A_PERSON else None


RESTRICTED_AREA = Rule("RESTRICTED_AREA", "ZONE_DWELL", "area", _in_area, lambda _: {})


# On the floor the middle of the body decides: ankles of someone lying down say little.
def _fallen(person: Person, polygon: Sequence[Point]) -> bool | None:
    if person.posture == "UNKNOWN":
        return None
    return person.movement.fallen and point_in_polygon(person.anchor, polygon)


def _motionless(person: Person, polygon: Sequence[Point]) -> bool | None:
    if person.posture == "UNKNOWN":
        return None
    return ((person.posture == "LYING" or person.movement.fallen) and person.movement.still
            and point_in_polygon(person.anchor, polygon))


FALL = Rule("FALL", "POSTURE_CHANGE", "fall", _fallen, lambda _: {}, min_confidence=0.2,
            counts_when_lost=True)
LYING_MOTIONLESS = Rule("LYING_MOTIONLESS", "POSTURE_STATE", "lying", _motionless, lambda _: {},
                        min_confidence=0.2)
RULES = {rule.behavior_code: rule for rule in (SITTING, RESTRICTED_AREA, FALL, LYING_MOTIONLESS)}
