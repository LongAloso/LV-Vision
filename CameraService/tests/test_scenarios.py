"""Zones through the real API and PostgreSQL, without logging in.

Only runs against an empty database made for it:
LV_TEST_DATABASE_URL=postgresql+psycopg://user:password@host/empty_db
"""

import base64
import os
import sys
import unittest
from pathlib import Path

TEST_DATABASE = os.getenv("LV_TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DATABASE or "postgresql+psycopg://nobody@localhost/none"
os.environ.setdefault("CAMERA_RTSP_KEY", base64.urlsafe_b64encode(bytes(32)).decode())
for name in ("INTERNAL_API_KEY", "JWT_KEY", "JWT_ISSUER", "JWT_AUDIENCE"):
    os.environ.setdefault(name, "fixture")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

URL = "http://detection-pose:8001/detect"
OLD_URL = "http://detection-sitting:8001/detect"


@unittest.skipIf(not TEST_DATABASE, "needs LV_TEST_DATABASE_URL")
class ScenarioApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from sqlalchemy import text

        from app.api.dependencies import require_manage, require_read
        from app.infrastructure.db.bootstrap import initialize
        from app.infrastructure.db.session import engine
        from app.main import app

        cls.engine, cls.text, cls.initialize = engine, staticmethod(text), staticmethod(initialize)
        with engine.begin() as db:
            db.execute(text("CREATE SCHEMA camera"))  # fails, on purpose, on a database already in use
        initialize()
        with engine.begin() as db:  # back to a table from before this change, holding a zone
            for column in ("dwell_seconds", "frame_width", "frame_height", "schedule"):
                db.execute(text(f"ALTER TABLE camera.scenarios DROP COLUMN IF EXISTS {column}"))
            db.execute(text("INSERT INTO camera.cameras (id, name, rtsp_url, is_active, target_fps, fps, p50_ms, p95_ms, "
                            "status_updated_at, created_at) VALUES ('cam-1', 'Cam', 'rtsp://camera/live', true, 5, "
                            "0, 0, 0, now(), now())"))
            db.execute(text("INSERT INTO camera.scenarios (id, camera_id, behavior_code, behavior_version, zone_id, "
                            "zone_polygon, zone_mode, detector_url, enabled, created_at) VALUES ('old', 'cam-1', "
                            "'PERSON_SITTING', 'v2', 'zone-old', '[[0,0],[9,0],[9,9]]', 'ANY', :url, true, now())"),
                       {"url": OLD_URL})
        initialize()
        initialize()  # every service start runs it again
        app.dependency_overrides[require_manage] = app.dependency_overrides[require_read] = lambda: {}
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        with cls.engine.begin() as db:
            db.execute(cls.text("DROP SCHEMA camera CASCADE"))
        cls.engine.dispose()

    def body(self, **changes):
        return {"cameraId": "cam-1", "behaviorCode": "RESTRICTED_AREA", "zoneId": "Kho", "detectorUrl": URL,
                "zonePolygon": [[0, 0], [90, 0], [90, 90]], "dwellSeconds": 5, **changes}

    def runtime(self):
        response = self.client.get("/api/cameras/cam-1/runtime",
                                   headers={"X-Internal-Key": os.environ["INTERNAL_API_KEY"]})
        self.assertEqual(200, response.status_code, response.text)
        return {row["zoneId"]: row for row in response.json()["scenarios"]}

    def test_zone_from_before_the_change_still_works(self):
        self.assertIsNone(self.runtime()["zone-old"]["dwellSeconds"])
        rows = self.client.get("/api/scenarios?cameraId=cam-1").json()["items"]
        self.assertIsNone(next(row for row in rows if row["id"] == "old")["dwellSeconds"])

    def test_zone_from_before_the_detector_was_renamed_can_be_switched(self):
        def old():
            return next(row for row in self.client.get("/api/scenarios?cameraId=cam-1").json()["items"] if row["id"] == "old")
        self.assertEqual(URL, old()["detectorUrl"])
        for enabled in (False, True):
            response = self.client.put("/api/scenarios/old", json={**old(), "enabled": enabled})
            self.assertEqual(200, response.status_code, response.text)
            self.assertIs(enabled, old()["enabled"])

    def test_restricted_area_reaches_the_detector_with_its_seconds(self):
        created = self.client.post("/api/scenarios", json=self.body())
        self.assertEqual((201, 5), (created.status_code, created.json().get("dwellSeconds")), created.text)
        path = f"/api/scenarios/{created.json()['id']}"
        self.addCleanup(self.client.delete, path)
        self.assertEqual(("RESTRICTED_AREA", 5), tuple(self.runtime()["Kho"][key]
                                                       for key in ("behaviorCode", "dwellSeconds")))
        self.assertEqual(200, self.client.put(path, json=self.body(dwellSeconds=30)).status_code)
        self.assertEqual(30, self.runtime()["Kho"]["dwellSeconds"])
        self.assertEqual(200, self.client.put(path, json=self.body(dwellSeconds=None)).status_code)
        self.assertIsNone(self.runtime()["Kho"]["dwellSeconds"])

    def test_the_size_of_the_picture_drawn_on_reaches_the_detector(self):
        created = self.client.post("/api/scenarios", json=self.body(frameWidth=1920, frameHeight=1080))
        self.assertEqual(201, created.status_code, created.text)
        self.addCleanup(self.client.delete, f"/api/scenarios/{created.json()['id']}")
        size = lambda row: (row["frameWidth"], row["frameHeight"])
        self.assertEqual([(1920, 1080)] * 2, [size(created.json()), size(self.runtime()["Kho"])])
        self.assertEqual((None, None), size(self.runtime()["zone-old"]))

    def test_hours_reach_the_detector_and_can_be_taken_away(self):
        hours = {"days": [5, 1, 5], "start": "22:00", "end": "06:00"}
        created = self.client.post("/api/scenarios", json=self.body(schedule=hours))
        self.assertEqual(201, created.status_code, created.text)
        path = f"/api/scenarios/{created.json()['id']}"
        self.addCleanup(self.client.delete, path)
        kept = {**hours, "days": [1, 5]}
        self.assertEqual([kept, kept], [created.json()["schedule"], self.runtime()["Kho"]["schedule"]])
        self.assertIsNone(self.runtime()["zone-old"]["schedule"])
        self.assertEqual(200, self.client.put(path, json=self.body(schedule=None)).status_code)
        self.assertIsNone(self.runtime()["Kho"]["schedule"])

    def test_wrong_values_are_refused(self):
        hours = {"days": [1], "start": "08:00", "end": "17:00"}
        for changes in (*({"schedule": {**hours, **wrong}} for wrong in (
                            {"days": []}, {"days": [0]}, {"days": [8]}, {"start": "24:00"}, {"end": "7:00"}, {"end": None})),
                        {"frameWidth": 1920}, {"frameHeight": 1080}, {"frameWidth": 0, "frameHeight": 0},
                        {"frameWidth": 80, "frameHeight": 90},  # smaller than the zone
                        {"dwellSeconds": 0}, {"dwellSeconds": 601}, {"dwellSeconds": "abc"}, {"dwellSeconds": 2.5},
                        {"zoneMode": "ALL"}, {"behaviorCode": "NO_HELMET"}, {"detectorUrl": "http://other/detect"}):
            response = self.client.post("/api/scenarios", json=self.body(**changes))
            self.assertEqual(422, response.status_code, changes)

    def test_all_behaviours_are_offered(self):
        items = self.client.get("/api/scenarios/detectors").json()["items"]
        self.assertEqual(["FALL", "LYING_MOTIONLESS", "PERSON_SITTING", "RESTRICTED_AREA"],
                         [item["behaviorCode"] for item in items])


if __name__ == "__main__":
    unittest.main()
