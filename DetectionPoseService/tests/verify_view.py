"""A camera that gets knocked, on the test stack: python scripts/test_stack.py verify view

The fake camera shows a still picture and shifts it by a tenth after 80 seconds, so this takes about two
and a half minutes. Creates and removes its own camera and zone.
"""

import subprocess
import time

from verify_phase2b_rtsp import ROOT, request

SHIFT_AFTER = 80
CAMERA = ["ffmpeg", "-v", "error", "-re", "-loop", "1", "-framerate", "10", "-t", "240", "-i", "/input.png",
          "-vf", f"scale=800:-2,crop=720:ih-ih/10:x='if(lt(t,{SHIFT_AFTER}),0,72)':y=0,scale=720:480", "-c:v", "libx264",
          "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-tune", "zerolatency", "-g", "10",
          "-f", "rtsp", "-rtsp_transport", "tcp", "rtsp://lv-rtsp-test:8554/knocked"]


def verify() -> None:
    status, login = request("POST", "/identityservice/api/auth/login", {"userNameOrEmail": "admin", "password": "Admin@123"})
    assert status == 200, status
    token = login.get("accessToken") or login.get("token")
    subprocess.run(["docker", "compose", "-f", "docker-compose.dev.yml", "-f", "docker-compose.test.yml", "exec", "-d",
                    "rtsp-test-video", *CAMERA], cwd=ROOT, check=True)
    shifted_at = time.monotonic() + SHIFT_AFTER
    time.sleep(3)
    status, camera = request("POST", "/cameraservice/cameras", {
        "name": "Camera bị xê dịch", "rtspUrl": "rtsp://lv-rtsp-test:8554/knocked", "targetFps": 5}, token=token)
    assert status == 201, status
    camera_id = camera["id"]
    accept = f"/detect/pose/streams/{camera_id}/accept-view"

    def stream() -> dict:
        items = request("GET", "/detect/pose/streams", token=token)[1]["items"]
        return next(item for item in items if item["cameraId"] == camera_id)

    try:
        assert request("POST", accept, token=token)[0] == 404, "A camera that is off has no view to accept"
        assert request("POST", "/detect/pose/streams/start", {"cameraId": camera_id}, token=token)[0] == 200
        while not stream()["moved"]:
            assert time.monotonic() < shifted_at + 60, ("Never told", stream())
            time.sleep(1)
        told_after = time.monotonic() - shifted_at
        assert told_after > 20, ("Told too early", told_after)
        assert request("POST", accept)[0] == 401, "Accepting a view needs a signed-in user"
        assert request("POST", accept, token=token)[0] == 200
        assert not stream()["moved"]
        print(f"View PASS: told {told_after:.0f} s after the picture shifted, accepted")
    finally:
        request("POST", "/detect/pose/streams/stop", {"cameraId": camera_id}, token=token)
        request("DELETE", f"/cameraservice/cameras/{camera_id}", token=token)


if __name__ == "__main__":
    verify()
