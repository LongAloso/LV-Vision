from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.domain.rules import FALL, LYING_MOTIONLESS, RESTRICTED_AREA, RULES, SITTING
from app.domain.zone import Point, valid_polygon


VIETNAM = timezone(timedelta(hours=7))  # no daylight saving time
CONFIRM_SECONDS = {SITTING.behavior_code: settings.sitting_confirm_seconds, RESTRICTED_AREA.behavior_code: 3.0,
                   FALL.behavior_code: 3.0, LYING_MOTIONLESS.behavior_code: 30.0}


def target_fps(runtime: dict) -> float:
    return max(5.0, min(10.0, float(runtime.get("targetFps", 10))))


def active_scenarios(runtime: dict) -> list[dict]:
    return [scenario for scenario in runtime.get("scenarios", [])
            if scenario.get("behaviorCode") in RULES
            and valid_polygon(scenario.get("zonePolygon", []))]


def zone_on(scenario: dict, frame_width: int, frame_height: int) -> list[Point]:
    """The zone in pixels of this frame: the camera may have another resolution than when it was drawn."""
    points = [(x, y) for x, y in scenario["zonePolygon"]]
    drawn_width, drawn_height = scenario.get("frameWidth"), scenario.get("frameHeight")
    if not (drawn_width and drawn_height) or (drawn_width, drawn_height) == (frame_width, frame_height):
        return points
    return [(x * frame_width / drawn_width, y * frame_height / drawn_height) for x, y in points]


def on_duty(scenario: dict, now: float) -> bool:
    """Whether the zone is watched at this moment (seconds since 1970); without hours it always is."""
    schedule = scenario.get("schedule")
    if not schedule:
        return True
    moment = datetime.fromtimestamp(now, VIETNAM)
    clock, today = f"{moment:%H:%M}", moment.isoweekday()
    yesterday = today - 1 or 7
    start, end, days = schedule["start"], schedule["end"], schedule["days"]
    if start < end:
        return today in days and start <= clock < end
    return (today in days and clock >= start) or (yesterday in days and clock < end)


def confirm_seconds(scenario: dict) -> float:
    """How long the rule must be broken before an alert; each zone may set its own."""
    return float(scenario.get("dwellSeconds") or CONFIRM_SECONDS[scenario["behaviorCode"]])
