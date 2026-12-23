from app.core.config import settings
from app.domain.rules import FALL, LYING_MOTIONLESS, RESTRICTED_AREA, RULES, SITTING
from app.domain.zone import valid_polygon


CONFIRM_SECONDS = {SITTING.behavior_code: settings.sitting_confirm_seconds, RESTRICTED_AREA.behavior_code: 3.0,
                   FALL.behavior_code: 3.0, LYING_MOTIONLESS.behavior_code: 30.0}


def target_fps(runtime: dict) -> float:
    return max(5.0, min(10.0, float(runtime.get("targetFps", 10))))


def active_scenarios(runtime: dict) -> list[dict]:
    return [scenario for scenario in runtime.get("scenarios", [])
            if scenario.get("behaviorCode") in RULES
            and valid_polygon(scenario.get("zonePolygon", []))]


def confirm_seconds(scenario: dict) -> float:
    """How long the rule must be broken before an alert; each zone may set its own."""
    return float(scenario.get("dwellSeconds") or CONFIRM_SECONDS[scenario["behaviorCode"]])
