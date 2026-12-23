import math

from app.domain.zone import Point


# Knee below hip, as a share of torso length. Measured on a real camera: sitting is mostly
# 0.1-0.45, standing 0.6 or more.
MAX_SITTING_KNEE_DROP = 0.45
# Further from upright than this is bending over or lying down.
MAX_TORSO_LEAN_DEG = 60


def angle_at(a: Point, center: Point, b: Point) -> float:
    u = (a[0] - center[0], a[1] - center[1])
    v = (b[0] - center[0], b[1] - center[1])
    length = math.hypot(*u) * math.hypot(*v)
    if length < 1e-6:
        return 180.0
    cosine = max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / length))
    return math.degrees(math.acos(cosine))


def posture_metrics(joints: list[Point | None]) -> tuple[str, float, float]:
    """Return SITTING, OTHER, or UNKNOWN when no side shows shoulder, hip and knee.

    Hip and knee angles change with the direction a person faces, so they are only reported.
    The decision uses how far the knee hangs below the hip, which holds from any direction.
    """
    candidates: list[tuple[float, float]] = []
    measured = False
    for shoulder, hip, knee in ((5, 11, 13), (6, 12, 14)):
        s, h, k = (joints[index] for index in (shoulder, hip, knee))
        if s is None or h is None or k is None or math.dist(s, h) < 1:
            continue
        measured = True
        lean = math.degrees(math.atan2(abs(s[0] - h[0]), h[1] - s[1]))
        if lean <= MAX_TORSO_LEAN_DEG and k[1] - h[1] <= MAX_SITTING_KNEE_DROP * math.dist(s, h):
            torso_angle = abs(math.degrees(math.atan2(s[1] - h[1], s[0] - h[0])))
            candidates.append((torso_angle, angle_at(s, h, k)))
    if candidates:
        torso, hip = min(candidates, key=lambda pair: pair[1])
        return "SITTING", round(torso, 1), round(hip, 1)
    return "OTHER" if measured else "UNKNOWN", 0.0, 180.0
