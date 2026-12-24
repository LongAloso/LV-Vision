"""A stand-in for the Zalo Bot server, so that no test ever writes to a real phone.

Used inside the unit tests, and as a container of the separate test stack (docker-compose.test.yml).
GET /control shows what arrived; POST /control changes how it answers. Pictures are counted, never kept.
"""

import json
import threading
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import time

TOKEN = "100:test-only-token"


class FakeZalo(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address=("127.0.0.1", 0)):
        super().__init__(address, Handler)
        self.guard = threading.Lock()
        self.got: list[dict] = []
        self.updates: list[dict] = []
        self.fail: dict[str, int] = {}  # method, or "*", to the error code it answers

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"

    def say(self, chat_id: str, text: str, chat_type: str = "PRIVATE", at: float | None = None) -> None:
        """Somebody writes to the bot."""
        stamp = int((at or time()) * 1000)
        with self.guard:
            self.updates.append({"event_name": "message.text.received", "message": {
                "message_id": f"in-{stamp}-{len(self.updates)}", "date": stamp, "message_type": "CHAT_TEXT", "text": text,
                "from": {"id": chat_id, "display_name": "Người thử", "is_bot": False},
                "chat": {"id": chat_id, "chat_type": chat_type}}})


class Handler(BaseHTTPRequestHandler):
    server: FakeZalo

    def log_message(self, *_):
        pass

    def answer(self, body: dict, status: int = 200) -> None:
        content = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def fields(self) -> dict:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        kind = self.headers.get("Content-Type", "")
        if not kind.startswith("multipart/"):
            return json.loads(body or b"{}")
        parts = message_from_bytes(f"Content-Type: {kind}\r\n\r\n".encode() + body).get_payload()
        found = {}
        for part in parts:
            content = part.get_payload(decode=True)
            name = part.get_param("name", header="content-disposition")
            found[name] = {"bytes": len(content), "jpeg": content[:2] == b"\xff\xd8"} if name == "photo" else content.decode()
        return found

    def do_GET(self):
        with self.server.guard:
            self.answer({"got": self.server.got, "fail": self.server.fail})

    def do_POST(self):
        fields, server = self.fields(), self.server
        if self.path == "/control":
            if "say" in fields:
                server.say(**fields["say"])
            with server.guard:
                server.fail = fields.get("fail", server.fail)
                if fields.get("clear"):
                    server.got.clear()
            return self.answer({"ok": True})
        token, _, method = self.path.removeprefix("/bot").partition("/")
        with server.guard:
            code = 401 if token != TOKEN else server.fail.get(method) or server.fail.get("*")
            if not code and method == "getUpdates":
                code = 0 if server.updates else 408
            if code:
                return self.answer({"ok": False, "description": f"Lỗi thử {code}", "error_code": code}, 503 if code == 503 else 200)
            if method == "getMe":
                result = {"id": "100", "account_name": "bot.thu", "display_name": "Bot thử", "account_type": "BASIC", "can_join_groups": False}
            elif method == "getUpdates":
                result = server.updates.pop(0)
            else:
                server.got.append({"method": method, **fields})
                result = {"message_id": f"out-{len(server.got)}", "date": int(time() * 1000)}
        self.answer({"ok": True, "result": result})


if __name__ == "__main__":
    FakeZalo(("0.0.0.0", 8090)).serve_forever()
