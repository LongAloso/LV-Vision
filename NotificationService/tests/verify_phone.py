"""Whole way to the phone: camera -> detector -> alert -> text and picture, and a lost camera.

Only runs on the separate test stack, where a stand-in answers instead of Zalo:
python scripts/test_stack.py verify phone
Only its own camera, zone, place, person, alerts and Redis messages are removed.
"""

import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from uuid import uuid4

from verify_phase2d import RTSP, all_alert_ids, clean_db, clean_streams, login, request

ZALO = os.getenv("LV_FAKE_ZALO_URL", "http://localhost:28090")


def zalo(body: dict | None = None) -> dict:
    operation = urllib.request.Request(ZALO + "/control", json.dumps(body).encode() if body is not None else None,
                                       {"Content-Type": "application/json"})
    with urllib.request.urlopen(operation, timeout=10) as response:
        return json.loads(response.read())


def wait_for(what: str, check, seconds: int):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = check()
        if found:
            return found
        time.sleep(.5)
    raise TimeoutError(f"{what}; phone got: {zalo()['got']}")


def verify() -> None:
    admin, mod = login("admin", os.getenv("LV_TEST_ADMIN_PASSWORD", "Admin@123")), login("mod", os.getenv("LV_TEST_MOD_PASSWORD", "Mod@123"))
    phones = "/notificationservice/phones"
    chat, name = f"chat-{uuid4().hex[:8]}", f"Camera Zalo {uuid4().hex[:6]}"
    assert request("GET", phones)[0] == 401 and request("POST", f"{phones}/pairing", {"name": "x"})[0] == 401
    status, listed, _ = request("GET", phones, token=admin)
    assert status == 200 and listed["bot"] == {"ready": True, "name": "Bot thử", "problem": None, "setup": False}, (status, listed)
    assert "test-only-token" not in json.dumps(listed)
    zalo({"clear": True, "fail": {}})

    place_id = camera_id = scenario_id = person_id = None
    mine = lambda: [item for item in zalo()["got"] if item["chat_id"] == chat]
    texts = lambda words: [item["text"] for item in mine() if words in item.get("text", "")]
    try:
        status, pairing, _ = request("POST", f"{phones}/pairing", {"name": "Người thử", "minSeverity": "WARNING", "withPhoto": True}, admin)
        assert status == 201 and pairing["state"] == "WAITING", (status, pairing)
        zalo({"say": {"chat_id": chat, "text": pairing["code"]}})
        wait_for("paired", lambda: request("GET", f"{phones}/pairing", token=admin)[1]["state"] == "PAIRED", 20)
        person_id = next(row["id"] for row in request("GET", phones, token=admin)[1]["people"] if row["name"] == "Người thử")
        wait_for("welcome", lambda: texts("Đã ghép xong"), 10)
        assert request("POST", f"{phones}/{person_id}/test", token=admin)[0] == 202
        wait_for("sample picture", lambda: [item for item in mine() if item["method"] == "sendPhoto"], 15)
        zalo({"clear": True})

        status, place, _ = request("POST", "/cameraservice/places", {"name": f"Phòng {uuid4().hex[:8]}"}, admin)
        assert status == 201, (status, place)
        place_id = place["id"]
        status, camera, _ = request("POST", "/cameraservice/cameras",
                                    {"name": name, "rtspUrl": RTSP, "placeId": place_id, "targetFps": 5}, admin)
        assert status == 201, (status, camera)
        camera_id = camera["id"]
        status, scenario, _ = request("POST", "/cameraservice/scenarios", {
            "cameraId": camera_id, "behaviorCode": "PERSON_SITTING", "behaviorVersion": "v2", "zoneId": "zone-phone-test",
            "zonePolygon": [[0, 0], [10000, 0], [10000, 10000], [0, 10000]]}, admin)
        assert status == 201, (status, scenario)
        scenario_id = scenario["id"]
        zalo({"fail": {"sendMessage": 503}})  # Zalo is away when it happens
        status, started, _ = request("POST", "/detect/pose/streams/start", {"cameraId": camera_id}, admin)
        assert status == 200, (status, started)
        alert_id = wait_for("alert", lambda: all_alert_ids(camera_id), 90)[0]
        time.sleep(3)
        assert not mine(), mine()
        zalo({"fail": {}})
        back = time.monotonic()
        wait_for("text and picture", lambda: len(mine()) >= 2, 70)
        waited = time.monotonic() - back
        text, picture = mine()[:2]
        assert text["method"] == "sendMessage" and place["name"] in text["text"] and name in text["text"], text
        assert picture["method"] == "sendPhoto" and picture["photo"]["jpeg"] and picture["photo"]["bytes"] > 10_000, picture
        alert = request("GET", f"/alertservice/alerts/{alert_id}", token=mod)[1]
        assert datetime.fromisoformat(alert["detectedAt"]) < datetime.now(timezone.utc)

        # The camera moves to an address where nothing answers: lost, not switched off.
        request("PATCH", f"/cameraservice/cameras/{camera_id}", {"rtspUrl": "rtsp://lv-rtsp-test:1/none"}, admin)
        wait_for("lost camera", lambda: texts("mất kết nối"), 60)
        request("PATCH", f"/cameraservice/cameras/{camera_id}", {"rtspUrl": RTSP}, admin)
        wait_for("camera is back", lambda: texts("đã kết nối lại"), 60)
        assert len(texts("mất kết nối")) == 1, mine()

        assert request("DELETE", f"{phones}/{person_id}", token=admin)[0] == 204
        person_id = None
        print(f"Phone PASS: pairing, test message, text then picture ({waited:.0f}s after Zalo was back), camera lost and back")
    finally:
        zalo({"fail": {}})
        if person_id:
            request("DELETE", f"{phones}/{person_id}", token=admin)
        if camera_id:
            request("POST", "/detect/pose/streams/stop", {"cameraId": camera_id}, admin)
        if scenario_id:
            request("DELETE", f"/cameraservice/scenarios/{scenario_id}", token=admin)
        if camera_id:
            alert_ids = all_alert_ids(camera_id)
            request("DELETE", f"/cameraservice/cameras/{camera_id}", token=admin)
            clean_db(camera_id)
            clean_streams(camera_id, alert_ids)
        if place_id:
            request("DELETE", f"/cameraservice/places/{place_id}", token=admin)


if __name__ == "__main__":
    verify()
