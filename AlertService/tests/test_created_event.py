"""What NotificationService is told about a new alert. Needs the packages in requirements.txt, no database."""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://nobody@localhost/none")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.store import Alert
from app.workers.consumer import created_event


class CreatedEventTests(unittest.TestCase):
    def test_the_event_says_who_what_where_and_when(self):
        alert = Alert(id="alert-1", severity="CRITICAL", title="Người bị ngã - Cửa chính", behavior_code="FALL",
                      behavior_name="Người bị ngã", camera_id="cam-1", camera_name="Cửa chính", place_name=None,
                      detected_at=datetime(2026, 12, 24, 14, 4, 12, tzinfo=timezone.utc),
                      snapshot_url="/detect/pose/evidence/2026-12-24/fall-1.jpg")
        self.assertEqual({
            "event": "lv.alert.created", "alertId": "alert-1", "severity": "CRITICAL", "title": "Người bị ngã - Cửa chính",
            "behaviorCode": "FALL", "behaviorName": "Người bị ngã", "cameraId": "cam-1", "cameraName": "Cửa chính",
            "placeName": None, "detectedAt": "2026-12-24T14:04:12+00:00",
            "snapshotUrl": "/detect/pose/evidence/2026-12-24/fall-1.jpg"}, created_event(alert))


if __name__ == "__main__":
    unittest.main()
