"""Whole way out of the house: all fine -> told; detector stopped -> told what is broken; back -> told again.

Only on the separate test stack, because it stops the detector: python scripts/test_stack.py verify outside
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "NotificationService" / "tests"))

from verify_phase2d import login, request

OUTSIDE = os.getenv("LV_FAKE_OUTSIDE_URL", "http://localhost:28091")
DETECTOR = "lv-detection-pose-test"


def got() -> list[dict]:
    with urllib.request.urlopen(OUTSIDE + "/control", timeout=10) as response:
        return json.loads(response.read())["got"]


def wait_for(what: str, check, seconds: int) -> float:
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        if check():
            return time.monotonic() - start
        time.sleep(.5)
    raise TimeoutError(f"{what}; told so far: {got()[-5:]}")


def docker(*arguments: str) -> str:
    return subprocess.run(["docker", *arguments], check=True, capture_output=True, text=True, encoding="utf-8", timeout=60).stdout


def verify() -> None:
    assert os.getenv("COMPOSE_PROJECT_NAME") == "lv-test", "only on the test stack: python scripts/test_stack.py verify outside"
    urllib.request.urlopen(urllib.request.Request(OUTSIDE + "/control", b"{}"), timeout=10).read()
    wait_for("all is well", lambda: got() and got()[-1]["kind"] == "alive", 30)
    token = login("admin", os.getenv("LV_TEST_ADMIN_PASSWORD", "Admin@123"))
    status, health, _ = request("GET", "/systemservice/system/health", token=token)
    assert status == 200 and health["outside"]["configured"] and health["outside"]["lastSentAt"], (status, health.get("outside"))
    assert "test-only-ping-id" not in json.dumps(health)
    assert request("GET", "/notificationservice/phones/internal/status")[0] == 401
    try:
        docker("stop", "-t", "3", DETECTOR)
        waited = wait_for("told what is broken", lambda: got()[-1]["kind"] == "fail", 60)
        assert got()[-1]["text"] == "Hỏng: Phát hiện hành vi", got()[-1]
    finally:
        docker("start", DETECTOR)
    wait_for("told that all is well again", lambda: got()[-1]["kind"] == "alive", 120)
    wait_for("detector healthy", lambda: docker("inspect", "-f", "{{.State.Health.Status}}", DETECTOR).strip() == "healthy", 90)
    assert "test-only-ping-id" not in docker("logs", "lv-system-test")
    print(f"Outside PASS: alive, detector stopped told by name after {waited:.0f}s, alive again")


if __name__ == "__main__":
    verify()
