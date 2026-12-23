import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.infrastructure.stream_probe import camera_problem  # noqa: E402


URL = "rtsp://user:fixture@camera:554/live"


class ProbeTests(unittest.TestCase):
    def problem(self, stderr="", *, code=1, stdout="", url=URL):
        done = subprocess.CompletedProcess([], code, stdout.encode(), stderr.encode())
        with mock.patch.object(subprocess, "run", return_value=done):
            return camera_problem(url)

    def test_reasons_from_real_ffmpeg_messages(self):
        for expected, message in (
            ("wrong_credentials", "[rtsp @ 0x5c4] method DESCRIBE failed: 401Unauthorized\n"
                                  f"{URL}: Server returned 401 Unauthorized (authorization failed)"),
            ("wrong_path", f"[rtsp @ 0x58] method DESCRIBE failed: 404Not Found\n{URL}: Server returned 404 Not Found"),
            ("unreachable", f"[tcp @ 0x5] Connection to tcp://camera:554?timeout=6000000 failed: Connection refused\n{URL}"),
            ("unreachable", "[tcp @ 0x5] Connection to tcp://10.0.0.9:554 failed: No route to host"),
            ("unreachable", "[tcp @ 0x5] Connection to tcp://10.0.0.9:554 failed: Connection timed out"),
            ("unreachable", "[tcp @ 0x6] Failed to resolve hostname camera: Name or service not known"),
            ("unknown", f"{URL}: Invalid data found when processing input"),
        ):
            self.assertEqual(expected, self.problem(message), message)

    def test_working_camera_has_no_problem(self):
        self.assertIsNone(self.problem(code=0, stdout="h264\n"))

    def test_camera_without_video_is_a_problem(self):
        self.assertEqual("unknown", self.problem(code=0, stdout=""))

    def test_text_inside_the_address_is_not_read_as_a_reason(self):
        url = "rtsp://user:401%20Unauthorized@camera/live?x=401 Unauthorized"
        self.assertEqual("unknown", self.problem(f"{url}: Invalid data found", url=url))

    def test_silent_camera_and_missing_tool(self):
        for error, expected in ((subprocess.TimeoutExpired("ffprobe", 12), "unreachable"),
                                (FileNotFoundError("ffprobe"), "unknown")):
            with mock.patch.object(subprocess, "run", side_effect=error):
                self.assertEqual(expected, camera_problem(URL))


if __name__ == "__main__":
    unittest.main()
