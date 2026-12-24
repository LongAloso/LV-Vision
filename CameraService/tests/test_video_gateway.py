"""The optional video gateway (MediaMTX), played by a small stand-in. Needs the packages in requirements.txt."""

import base64
import json
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://nobody@localhost/none")
os.environ.setdefault("CAMERA_RTSP_KEY", base64.urlsafe_b64encode(bytes(32)).decode())
for name in ("INTERNAL_API_KEY", "JWT_KEY", "JWT_ISSUER", "JWT_AUDIENCE"):
    os.environ.setdefault(name, "fixture")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import httpx

    from app.infrastructure.video_gateway import VideoGateway
    MISSING = False
except ModuleNotFoundError as error:
    if error.name and error.name.startswith("app"):
        raise
    MISSING = True

DIRECT = "rtsp://user:fixture@camera/live"


class Gateway:
    """The part of the MediaMTX control API that is used; it forgets everything when restarted."""

    def __init__(self):
        self.paths, self.changes, self.down = {}, [], False

    def __call__(self, request):
        if self.down:
            raise httpx.ConnectError("down")
        if request.headers.get("authorization") != "Basic " + base64.b64encode(b"admin:key").decode():
            return httpx.Response(401)
        action, name = request.url.path.removeprefix("/v3/config/paths/").split("/", 1)
        if action == "add":
            if name in self.paths:
                return httpx.Response(400)
        elif name not in self.paths:
            return httpx.Response(404)
        if action == "get":
            return httpx.Response(200, json=self.paths[name])
        self.changes.append(action)
        if action == "delete":
            del self.paths[name]
        else:
            self.paths[name] = {**self.paths.get(name, {}), **json.loads(request.content)}
        return httpx.Response(200)


@unittest.skipIf(MISSING, "needs the packages in requirements.txt")
class VideoGatewayTests(unittest.TestCase):
    def setUp(self):
        self.server = Gateway()
        self.gateway = self.make(cameras="cam-1, cam-2")

    def make(self, api="http://gateway:9997", cameras="all", key="key"):
        return VideoGateway(api, "rtsp://gateway:8554", key, "p@ss", cameras, httpx.MockTransport(self.server))

    def test_off_by_default_and_for_cameras_not_named(self):
        for gateway in (self.make(api=""), self.make(cameras=""), self.make(cameras="cam-2")):
            self.assertEqual({"rtspUrl": DIRECT}, gateway.addresses("cam-1", DIRECT))
        self.assertEqual([], self.server.changes)

    def test_the_detector_watches_the_gateway_but_checks_the_camera_itself(self):
        self.assertEqual({"rtspUrl": "rtsp://viewer:p%40ss@gateway:8554/cam-1", "probeUrl": DIRECT},
                         self.gateway.addresses("cam-1", DIRECT))
        path = self.server.paths["cam-1"]
        self.assertEqual((DIRECT, True), (path["source"], path["sourceOnDemand"]))

    def test_nothing_is_sent_again_while_nothing_changed(self):
        for _ in range(3):
            self.gateway.addresses("cam-1", DIRECT)
        self.assertEqual(["add"], self.server.changes)

    def test_a_new_camera_address_and_a_restarted_gateway_are_picked_up(self):
        self.gateway.addresses("cam-1", DIRECT)
        self.gateway.addresses("cam-1", DIRECT + "2")
        self.assertEqual(DIRECT + "2", self.server.paths["cam-1"]["source"])
        self.server.paths.clear()
        self.gateway.addresses("cam-1", DIRECT + "2")
        self.assertEqual(["add", "patch", "add"], self.server.changes)

    def test_without_the_gateway_the_camera_is_still_watched(self):
        self.server.down = True
        with self.assertLogs(level="WARNING") as logs:
            self.assertEqual({"rtspUrl": DIRECT}, self.gateway.addresses("cam-1", DIRECT))
            self.gateway.forget("cam-1")
        self.assertNotIn("fixture", "".join(logs.output))
        self.server.down = False
        with self.assertLogs(level="WARNING"):  # refused by the gateway
            self.assertEqual({"rtspUrl": DIRECT}, self.make(key="wrong").addresses("cam-1", DIRECT))

    def test_a_deleted_camera_leaves_the_gateway(self):
        self.gateway.addresses("cam-1", DIRECT)
        self.gateway.forget("cam-1")
        self.gateway.forget("cam-1")
        self.assertEqual({}, self.server.paths)


if __name__ == "__main__":
    unittest.main()
