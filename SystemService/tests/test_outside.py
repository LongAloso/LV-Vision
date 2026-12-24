"""What the watcher outside the house is told, and when. Needs the packages in requirements.txt."""

import json
import logging
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_outside import SECRET, FakeOutside

try:
    from fastapi.testclient import TestClient

    from app import main, outside
    from app.outside import Outside, broken_parts
except ModuleNotFoundError as error:
    if error.name and error.name.startswith("app"):
        raise
    main = None

START = datetime(2026, 12, 24, 3, 0, tzinfo=timezone.utc)
ADDRESSES = {"detection-pose": "/pose", "camera-service": "/camera", "alert-service": "/alert", "notification-service": "/notification"}


@unittest.skipIf(main is None, "needs the packages in requirements.txt")
class OutsideTests(unittest.TestCase):
    def setUp(self):
        self.server = FakeOutside()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.broken: list[str] = []
        self.watch = self.make(self.server.url)

    def make(self, address):
        watch = Outside(address, lambda: list(self.broken), pauses=(0, 0))
        return watch

    def at(self, minutes, watch=None):
        (watch or self.watch).round(START + timedelta(minutes=minutes))

    def kinds(self):
        return [item["kind"] for item in self.server.got]

    def test_everything_fine_is_told_every_round(self):
        self.at(0), self.at(2)
        self.assertEqual([{"kind": "alive", "text": ""}] * 2, self.server.got)
        self.assertEqual({"configured": True, "problem": None, "lastSentAt": (START + timedelta(minutes=2)).isoformat(),
                          "broken": []}, self.watch.status())

    def test_a_short_fault_is_silence_and_a_long_one_names_the_part(self):
        self.at(0)
        self.broken = ["Phát hiện hành vi"]
        self.at(2), self.at(4), self.at(6)  # four minutes broken
        self.assertEqual(["alive"], self.kinds())
        self.at(7)
        self.assertEqual({"kind": "fail", "text": "Hỏng: Phát hiện hành vi"}, self.server.got[-1])
        self.broken = []
        self.at(9)
        self.assertEqual(["alive", "fail", "alive"], self.kinds())

    def test_a_restart_in_between_starts_the_count_again(self):
        self.broken = ["Cảnh báo"]
        self.at(0), self.at(4)
        self.broken = []
        self.at(4.5)
        self.broken = ["Cảnh báo"]
        self.at(5), self.at(9)
        self.assertEqual(["alive"], self.kinds())

    def test_after_the_computer_slept_a_fault_is_counted_from_the_wake_up(self):
        self.broken = ["Cảnh báo"]
        self.at(0)
        self.at(600)  # ten hours without a single round: services are only just starting again
        self.assertEqual([], self.kinds())
        self.at(602), self.at(604), self.at(605)
        self.assertEqual(["fail"], self.kinds())

    def test_a_shaky_network_is_tried_three_times(self):
        self.server.fail = [502, 502]
        self.at(0)
        self.assertEqual(["alive"], self.kinds())
        self.server.fail = [502, 502, 502]
        self.at(2)
        self.assertEqual(["alive"], self.kinds())
        self.assertEqual("Không gửi được tín hiệu ra ngoài.", self.watch.status()["problem"])
        self.assertEqual(START.isoformat(), self.watch.status()["lastSentAt"])
        self.at(4)
        self.assertIsNone(self.watch.status()["problem"])

    def test_a_wrong_address_is_not_taken_for_success(self):
        watch = self.make(self.server.url + "x")
        self.at(0, watch)
        self.assertEqual(("Địa chỉ báo không đúng. Hãy chép lại từ trang của dịch vụ.", None),
                         (watch.status()["problem"], watch.status()["lastSentAt"]))

    def test_without_an_address_nothing_is_called(self):
        for address, problem in (("", "Chưa bật theo dõi từ bên ngoài."), ("  ", "Chưa bật theo dõi từ bên ngoài."),
                                 ("not an address", "Địa chỉ báo không đúng dạng.")):
            watch = self.make(address)
            self.at(0, watch)
            watch.start()
            self.assertEqual((False, problem, True), (watch.status()["configured"], watch.status()["problem"], watch.healthy))
            watch.stop()
        self.assertEqual([], self.server.got)

    def test_the_address_is_never_written_down(self):
        lines = []
        handler = logging.Handler(level=0)
        handler.emit = lambda record: lines.append(record.getMessage() + str(record.exc_info or ""))
        root = logging.getLogger()
        level = root.level
        root.addHandler(handler), root.setLevel(logging.DEBUG)
        self.addCleanup(lambda: (root.removeHandler(handler), root.setLevel(level)))
        self.server.fail = [502]
        self.at(0)
        gone = self.make(f"http://127.0.0.1:1/{SECRET}")
        self.at(0, gone)
        self.at(0, self.make(self.server.url + "x"))
        self.assertNotIn(SECRET, "\n".join(lines) + json.dumps([self.watch.status(), gone.status()]))

    def test_the_thread_keeps_going_when_looking_fails_and_health_notices_a_dead_one(self):
        def look():
            if not calls:
                calls.append(1)
                raise RuntimeError("one bad look")
            return []
        calls = []
        watch = Outside(self.server.url, look, every=.05, pauses=(0, 0))
        watch.start()
        self.addCleanup(watch.stop)
        end = time.monotonic() + 5
        while not self.server.got and time.monotonic() < end:
            time.sleep(.02)
        self.assertEqual("alive", self.kinds()[0])
        self.addCleanup(setattr, main, "outside_watch", main.outside_watch)
        main.outside_watch = watch
        client = TestClient(main.app)
        self.assertEqual(200, client.get("/health").status_code)
        watch.stop()
        self.assertEqual(503, client.get("/health").status_code)

    def test_only_parts_that_matter_for_watching_count(self):
        def ask(address):
            if address == "/notification/zalo":
                return zalo
            return None if address in down else {}
        parts = {**ADDRESSES, "zalo": "/notification/zalo"}
        down, zalo = set(), {"rejected": False}
        self.assertEqual([], broken_parts(ask, lambda: True, parts))
        down = {"/pose", "/camera", "/alert", "/notification"}
        self.assertEqual(["Phát hiện hành vi", "Quản lý camera", "Cảnh báo", "Thông báo", "Hàng đợi"],
                         broken_parts(ask, lambda: False, parts))
        down, zalo = set(), {"rejected": True}
        self.assertEqual(["Bot Zalo bị từ chối"], broken_parts(ask, lambda: True, parts))
        zalo = None  # a version without this address, or it is busy: not a reason to alarm
        self.assertEqual([], broken_parts(ask, lambda: True, parts))


if __name__ == "__main__":
    unittest.main()
