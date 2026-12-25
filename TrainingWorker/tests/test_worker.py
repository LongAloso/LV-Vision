"""Looking after the training process, with a small script in place of the real one. No graphics card needed; Linux only.

    python tests/test_worker.py
"""

import http.server
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from app import child, main

ID = "training-0123456789ab"
ORDER = {"id": ID, "classes": ["Điện thoại"], "size": 416, "rounds": 3}
# What the script knows: its folder, `say` to write its status, and how often it was started.
START = """
import json, pathlib, sys, time
folder = pathlib.Path(sys.argv[1]); count = folder / "starts"; starts = int(count.read_text()) + 1 if count.exists() else 1
count.write_text(str(starts))
def say(**what): (folder / "new").write_text(json.dumps({"beat": time.time(), **what})); (folder / "new").replace(folder / "status.json")
limit = folder / "limit.json"; limit = json.loads(limit.read_text())["batch"] if limit.exists() else 16
"""


class Service:
    """ModelService as far as the worker can tell."""

    def __init__(self) -> None:
        self.answer, self.heard, self.up = {"do": "WAIT", "work": None, "hold": False, "keep": []}, [], True

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not self.up:
            raise httpx.ConnectError("away")
        self.heard.append(json.loads(request.content))
        return httpx.Response(200, json=self.answer)

    def says(self, do, keep=(ID,), **more):
        self.answer = {"do": do, "work": ORDER if do == "WORK" else None, "hold": False, "keep": list(keep), **more}


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.work, self.service = Path(folder.name), Service()
        self.patch(main, "WORK", self.work)
        card = mock.Mock(**{"name.return_value": "GTX"})
        self.worker = main.Worker(httpx.Client(transport=httpx.MockTransport(self.service), base_url="http://service"), card)
        self.addCleanup(lambda: self.worker.hand and self.worker.hand.kill())

    def patch(self, where, name, value):
        patcher = mock.patch.object(where, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def begin(self, script):
        self.patch(main, "CHILD", [sys.executable, "-c", START + script])
        self.service.says("WORK")
        self.worker.turn()

    def until(self, true, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.worker.turn()
            if true(self.service.heard[-1] if self.service.heard else {}):
                return self.service.heard[-1]
            time.sleep(.05)
        self.fail(f"last heard: {self.service.heard[-1]}")

    def starts(self):
        return int((self.work / ID / "starts").read_text())


class WorkerTests(Case):
    def test_from_order_to_done(self):
        self.worker.turn()
        self.assertEqual({"card": "GTX", "step": "IDLE"}, self.service.heard[-1])
        (self.work / "training-old").mkdir()
        self.begin("say(step='LEARNING', share=.5, speed=20, batch=12, rounds=[{'round': 1}]); time.sleep(1)")
        self.assertFalse((self.work / "training-old").exists())
        self.assertEqual(ORDER, json.loads((self.work / ID / "order.json").read_text(encoding="utf-8")))
        heard = self.until(lambda told: told["step"] == "LEARNING")
        self.assertEqual({"card": "GTX", "training": ID, "step": "LEARNING", "share": .5, "speed": 20, "batch": 12, "rounds": [{"round": 1}]}, heard)
        self.until(lambda told: told["step"] == "SENDING")
        self.service.says("DROP", keep=())
        self.worker.turn()
        self.assertIsNone(self.worker.hand)
        self.assertEqual([], list(self.work.iterdir()))

    def test_stopping_kills_it_with_its_helpers(self):
        self.begin("import subprocess; helper = subprocess.Popen(['sleep', '60']); say(step='LEARNING', batch=helper.pid); time.sleep(60)")
        helper = self.until(lambda told: told.get("batch"))["batch"]
        self.service.says("DROP", keep=())
        self.worker.turn()
        time.sleep(.2)
        state = Path(f"/proc/{helper}/stat")
        self.assertTrue(not state.exists() or state.read_text().split()[2] == "Z")

    def test_pausing_and_going_on(self):
        self.begin("say(step='LEARNING')\nwhile not (folder / 'pause').exists(): time.sleep(.02)\nsys.exit(3)")
        self.until(lambda told: told["step"] == "LEARNING")
        self.service.says("PAUSE")
        self.until(lambda told: told["step"] == "PAUSED")
        self.service.says("WAIT")
        self.worker.turn()
        self.assertIsNone(self.worker.hand)
        self.assertTrue((self.work / ID).exists())
        self.service.says("WORK")
        self.worker.turn()
        self.assertFalse((self.work / ID / "pause").exists())
        self.until(lambda told: self.starts() == 2)

    def test_too_little_memory_on_the_card(self):
        self.begin("say(step='LEARNING', batch=limit); sys.exit(4 if limit > 4 else 0)")
        self.until(lambda told: told["step"] == "SENDING")
        self.assertEqual((3, {"batch": 4}), (self.starts(), main.read(self.work / ID / "limit.json")))

    def test_too_little_memory_whatever_is_tried(self):
        self.begin("say(step='LEARNING', batch=limit); sys.exit(4)")
        self.assertIn("không đủ bộ nhớ", self.until(lambda told: told["step"] == "FAILED")["problem"])
        self.assertEqual(4, self.starts())  # 16, 8, 4, 2

    def test_breaking_off_at_the_same_place_three_times(self):
        self.begin("say(step='LEARNING', rounds=[1]); sys.exit(1)")
        self.assertIn("3 lần", self.until(lambda told: told["step"] == "FAILED")["problem"])
        self.assertEqual(3, self.starts())

    def test_breaking_off_but_getting_ahead(self):
        self.begin("say(step='LEARNING', rounds=[1] * starts); sys.exit(0 if starts == 6 else 1)")
        self.until(lambda told: told["step"] == "SENDING")

    def test_what_it_says_itself_is_passed_on(self):
        self.begin("say(problem='Gói ảnh có tệp lạ.'); sys.exit(5)")
        self.assertEqual("Gói ảnh có tệp lạ.", self.until(lambda told: told["step"] == "FAILED")["problem"])
        self.assertEqual(1, self.starts())

    def test_hanging(self):
        self.patch(main, "STUCK_SECONDS", .5)
        self.begin("say(step='LEARNING')\nif starts == 1: time.sleep(60)")
        self.until(lambda told: told["step"] == "SENDING")
        self.assertEqual(2, self.starts())

    def test_held_while_the_ai_needs_the_computer(self):
        self.patch(main, "STUCK_SECONDS", .5)
        self.begin("for n in range(10**6): say(step='LEARNING', share=n / 1e6); time.sleep(.01)")
        self.until(lambda told: told.get("share", 0) > 0)
        self.service.says("WORK", hold=True)
        self.worker.turn()
        shares = set()
        for _ in range(15):  # longer than it may be silent otherwise
            self.worker.turn()
            time.sleep(.1)
            shares.add(self.service.heard[-1]["share"])
        self.assertLessEqual(len(shares), 2)
        self.service.says("WORK")
        self.until(lambda told: told["share"] > max(shares))
        self.assertEqual(1, self.starts())

    def test_model_service_is_away(self):
        self.begin("for n in range(100): say(step='LEARNING', share=n / 100); time.sleep(.01)")
        self.service.up = False
        for _ in range(30):
            self.worker.turn()
            time.sleep(.1)
        self.service.up = True
        self.assertEqual("SENDING", self.until(lambda told: True)["step"])
        self.assertEqual(1, self.starts())

    def test_an_order_cannot_point_outside_the_folder(self):
        with self.assertRaises(ValueError):
            main.Learning({**ORDER, "id": "../../etc"})


class FetchTests(unittest.TestCase):
    """Against a real web server, as an answer can break off in many ways."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.answers = Path(folder.name), []
        case = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                status, content, length = case.answers.pop(0)
                self.send_response(status)
                self.send_header("Content-Length", str(length or len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *_):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for patcher in (mock.patch.dict(os.environ, {"MODEL_SERVICE_URL": f"http://127.0.0.1:{server.server_port}", "INTERNAL_API_KEY": "k"}),
                        mock.patch.object(child, "KEEP_FREE_BYTES", 0), mock.patch.object(child.time, "sleep")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def package(self, *names):
        file = io.BytesIO()
        with zipfile.ZipFile(file, "w") as archive:
            for name in names:
                archive.writestr(name, "x" * 1000)
        return file.getvalue()

    def fetch(self):
        child.fetch(self.folder, ORDER, child.Status(self.folder))

    def test_until_it_has_come_through_whole(self):
        name = f"images/train/{'a' * 20}.jpg"
        good = self.package(name)
        self.answers = [(503, b"", 0), (200, good[:500], len(good)), (200, good, 0)]
        self.fetch()
        self.assertTrue((self.folder / "data" / name).is_file())
        self.fetch()  # not again: there is no answer left
        self.assertFalse((self.folder / "pictures.zip").exists())

    def test_only_what_belongs_there(self):
        for name in ("../evil.py", "images/test/" + "a" * 20 + ".jpg", "images/train/a.py"):
            self.answers = [(200, self.package(name), 0)]
            with self.assertRaisesRegex(child.Told, "tệp lạ"):
                self.fetch()

    def test_refused(self):
        self.answers = [(404, b'{"message": "gone"}', 0)]
        with self.assertRaisesRegex(child.Told, "gone"):
            self.fetch()

    def test_pausing_while_it_waits(self):
        (self.folder / "pause").touch()
        with self.assertRaises(SystemExit) as left:
            self.fetch()
        self.assertEqual(child.PAUSED, left.exception.code)


if __name__ == "__main__":
    unittest.main()
