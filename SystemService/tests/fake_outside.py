"""A stand-in for the watcher outside the house (Healthchecks.io), so that no test ever touches a real one.

It answers like the real one: a wrong address also gets HTTP 200, only the text differs.
GET /control shows what arrived; POST /control changes how it answers.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SECRET = "test-only-ping-id"


class FakeOutside(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address=("127.0.0.1", 0)):
        super().__init__(address, Handler)
        self.got: list[dict] = []
        self.fail: list[int] = []  # one HTTP status for each of the next calls

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/{SECRET}"


class Handler(BaseHTTPRequestHandler):
    server: FakeOutside

    def log_message(self, *_):
        pass

    def answer(self, body: str, status: int = 200) -> None:
        content = body.encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self.answer(json.dumps({"got": self.server.got}))

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        if self.path == "/control":
            self.server.got.clear()
            return self.answer("{}")
        if self.server.fail:
            return self.answer("no", self.server.fail.pop(0))
        secret, _, kind = self.path.lstrip("/").partition("/")
        if secret != SECRET:
            return self.answer("OK (not found)")
        self.server.got.append({"kind": kind or "alive", "text": body})
        self.answer("OK")


if __name__ == "__main__":
    FakeOutside(("0.0.0.0", 8091)).serve_forever()
