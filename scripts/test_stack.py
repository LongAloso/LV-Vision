"""Bộ thử riêng: một hệ thống thứ hai với dữ liệu và tài khoản riêng, không đụng hệ thống đang dùng.

    python scripts/test_stack.py up            # bật (cần các image đã build và khoảng 3 GB bộ nhớ trống)
    python scripts/test_stack.py up --gateway  # như trên, nhưng video đi qua cổng video
    python scripts/test_stack.py verify        # chạy mọi bài kiểm tra trọn luồng verify_*.py
    python scripts/test_stack.py verify rtsp   # chỉ những bài có chữ này trong tên
    python scripts/test_stack.py verify training   # huấn luyện thật vài phút; chỉ chạy khi gọi tên, cần card NVIDIA và máy khỏe
    python scripts/test_stack.py down          # tắt và xóa toàn bộ dữ liệu của bộ thử

Web của bộ thử: http://localhost:23000, tài khoản mẫu admin và mod (mật khẩu trong IdentityService/README.md).
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "lv-test"
COMPOSE = ["docker", "compose", "-p", PROJECT, "--env-file", "docker-compose.test.env",
           "-f", "docker-compose.dev.yml", "-f", "docker-compose.test.yml"]
NEEDED_GB = 3.0
# The accounts check comes last: it signs in so often that the next check would be refused for a minute.
CHECKS = ["CameraService/tests/verify_phase2a.py", "DetectionPoseService/tests/verify_phase2b.py",
          "DetectionPoseService/tests/verify_phase2b_rtsp.py", "DetectionPoseService/tests/verify_view.py",
          "AlertService/tests/verify_phase2c.py",
          "NotificationService/tests/verify_phase2d.py", "NotificationService/tests/verify_phone.py",
          "ReportService/tests/verify_phase3_reports.py", "SystemService/tests/verify_outside.py",
          "ModelService/tests/verify_models.py", "ModelService/tests/verify_datasets.py",
          "IdentityService/tests/verify_accounts.py"]

# Only when asked for by name: it really trains, which takes minutes of an NVIDIA card and 4 GB more memory.
ON_REQUEST = ["ModelService/tests/verify_training.py"]


def compose(*arguments: str, **extra: str) -> int:
    return subprocess.run([*COMPOSE, *arguments], cwd=ROOT, env={**os.environ, **extra}).returncode


def free_gb() -> float:
    text = subprocess.run(["docker", "run", "--rm", "--pull", "never", "--entrypoint", "cat",
                           "lv-vision-camera-service", "/proc/meminfo"], capture_output=True, text=True, check=True).stdout
    return next(int(line.split()[1]) for line in text.splitlines() if line.startswith("MemAvailable")) / 1024 ** 2


def up(gateway: bool) -> int:
    free = free_gb()
    if free < NEEDED_GB:
        print(f"Docker chỉ còn trống {free:.1f} GB, bộ thử cần khoảng {NEEDED_GB:.0f} GB. Không bật, để hệ thống đang dùng không bị ảnh hưởng.")
        return 1
    wanted = {"VIDEO_GATEWAY_URL": "http://video-gateway:9997", "VIDEO_GATEWAY_CAMERAS": "all"} if gateway else {
        "VIDEO_GATEWAY_URL": "", "VIDEO_GATEWAY_CAMERAS": ""}
    failed = compose(*(["--profile", "gateway"] if gateway else []), "up", "-d", "--no-build", "--wait",
                     "--wait-timeout", "240", **wanted)
    print("Chưa bật được, xem lỗi ở trên." if failed else f"Đã bật. Docker còn trống {free_gb():.1f} GB. Web: http://localhost:23000")
    return failed


def verify(only: str = "") -> int:
    """One after another, so that each check has the computer to itself."""
    # The project name decides which containers the checks touch, so it is always set here.
    environment = {**os.environ, "COMPOSE_PROJECT_NAME": PROJECT, "COMPOSE_ENV_FILES": "docker-compose.test.env",
                   "LV_GATEWAY_URL": "http://127.0.0.1:28888", "LV_WEB_URL": "http://127.0.0.1:23000",  # "localhost" costs 2 seconds a request on Windows
                   "LV_TEST_MIN_FPS": "2",  # shares the machine with the detector in use
                   "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    failures = 0
    for check in [check for check in CHECKS if only in check] + [check for check in ON_REQUEST if only and only in check]:
        started = time.monotonic()
        run = lambda: subprocess.run([sys.executable, check], cwd=ROOT, env=environment, capture_output=True,
                                     text=True, encoding="utf-8", errors="replace")
        done = run()
        if done.returncode and "rate_limited" in done.stdout + done.stderr:
            time.sleep(61)  # five sign-ins a minute are allowed, and the checks before this one used them up
            done = run()
        failures += done.returncode != 0
        print(f"{'ĐẠT ' if done.returncode == 0 else 'HỎNG'} {check} ({time.monotonic() - started:.0f} giây)")
        lines = (done.stdout + done.stderr).strip().splitlines()
        print("     " + "\n     ".join(lines[-1:] if done.returncode == 0 else lines[-12:]), flush=True)
    return failures


def main(arguments: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    match arguments:
        case ["up", *options] if options in ([], ["--gateway"]):
            return up(bool(options))
        case ["verify", *only] if len(only) < 2:
            return verify(*only)
        case ["down"]:
            return compose("--profile", "gateway", "--profile", "train", "down", "-v", "--remove-orphans")
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
