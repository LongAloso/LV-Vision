"""Adding, trying, choosing and deleting models through web and gateway: python scripts/test_stack.py verify models

LV_REAL_MODEL and LV_REAL_PICTURE (optional) also try a real YOLO model; the picture must show a person.
"""

import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4

from small_models import yolo

WEB = os.getenv("LV_WEB_URL", "http://localhost:23000")
MODELS = "/modelservice/models"
PURPOSE = f"Bài thử {uuid4().hex[:6]}"  # one of each run stays, see the end
DETAILS = {"purpose": PURPOSE, "learnedFrom": "Model giả", "license": "Không có"}
PICTURE = Path(__file__).resolve().parents[2] / "NotificationService/app/sample.jpg"


def request(method: str, path: str, body=None, token: str = "", kind: str = "application/json"):
    data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": kind, **({"Authorization": f"Bearer {token}"} if token else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(WEB + path, data, headers, method=method), timeout=120) as answer:
            raw, status = answer.read(), answer.status
    except urllib.error.HTTPError as answer:
        raw, status = answer.read(), answer.code
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, raw[:200]


def send(path: str, name: str, content: bytes, token: str, **texts: str):
    edge = uuid4().hex
    parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode() for key, value in texts.items()]
    parts.append(f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n\r\n'.encode() + content + b"\r\n")
    return request("POST", path, b"".join(parts) + f"--{edge}--\r\n".encode(), token, f"multipart/form-data; boundary={edge}")


def sign_in(name: str, password: str) -> str:
    status, login = request("POST", "/identityservice/api/auth/login", {"userNameOrEmail": name, "password": password})
    assert status == 200, (name, status)
    return login.get("accessToken") or login.get("token")


def verify() -> None:
    admin, moderator = sign_in("admin", "Admin@123"), sign_in("mod", "Mod@123")
    small, picture = yolo([[32, 32, 20, 10, .9, .1]]), PICTURE.read_bytes()
    mine: list[dict] = []

    def states() -> dict:
        return {item["version"]: item["state"] for item in request("GET", MODELS, token=admin)[1]["items"] if item["purposeName"] == PURPOSE}

    try:
        assert request("GET", MODELS)[0] == 401
        assert request("GET", MODELS, token=moderator)[0] == 403
        assert send(MODELS, "a.onnx", small, moderator, **DETAILS)[0] == 403
        assert send(MODELS, "a.pt", small, admin, **DETAILS)[0] == 422
        assert send(MODELS, "a.onnx", b"not a model", admin, **DETAILS)[0] == 422
        assert states() == {}

        # 45 MB: more than the 1 MB of the web server and the 30 MB of the gateway allow elsewhere.
        large = yolo([[32, 32, 20, 10, .9, .1]], extra={"filler": "x" * 45 * 1024 ** 2})
        for content in (small, large):
            status, item = send(MODELS, "a.onnx", content, admin, **DETAILS)
            assert status == 201, (status, item)
            mine.append(item)
        one, two = mine
        assert send(MODELS, "a.onnx", small, admin, **DETAILS)[0] == 409
        status, answer = send(MODELS, "a.onnx", b"x" * 210 * 1024 ** 2, admin, **DETAILS)
        assert status == 413, (status, answer)

        status, trial = send(f"{MODELS}/{one['id']}/try", "a.jpg", picture, admin)
        assert status == 200 and [box["name"] for box in trial["boxes"]] == ["phone"], (status, trial)
        assert request("POST", f"{MODELS}/{one['id']}/use", token=moderator)[0] == 403
        assert request("POST", f"{MODELS}/{one['id']}/use", token=admin)[0] == 200
        assert request("POST", f"{MODELS}/{two['id']}/use", token=admin)[0] == 200
        assert states() == {1: "RETIRED", 2: "ACTIVE"}, states()
        assert request("POST", f"{MODELS}/{one['id']}/use", token=admin)[0] == 200
        assert states() == {1: "ACTIVE", 2: "RETIRED"}, states()
        assert request("DELETE", f"{MODELS}/{one['id']}", token=admin)[0] == 409

        real = ""
        if os.getenv("LV_REAL_MODEL"):
            status, item = send(MODELS, "real.onnx", Path(os.environ["LV_REAL_MODEL"]).read_bytes(), admin, **DETAILS)
            assert status == 201, (status, item)
            mine.append(item)
            status, trial = send(f"{MODELS}/{item['id']}/try", "a.jpg", Path(os.environ["LV_REAL_PICTURE"]).read_bytes(), admin)
            assert status == 200 and "person" in {box["name"] for box in trial["boxes"]}, (status, trial)
            real = f"; real model of {len(item['classes'])} classes in {trial['ms']} ms: {trial['boxes']}"
        print("Models PASS: rights, refused files, 45 MB upload, try, choose, go back, delete" + real)
    finally:
        # The version in use cannot be deleted, so the test stack keeps that one until it is taken down.
        for item in mine[1:]:
            request("DELETE", f"{MODELS}/{item['id']}", token=admin)


if __name__ == "__main__":
    verify()
