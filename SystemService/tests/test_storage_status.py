"""The health screen repeats what the detector's cleanup wrote. Needs the packages in requirements.txt."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from app import main
except ModuleNotFoundError as error:
    if error.name and error.name.startswith("app"):
        raise
    main = None


@unittest.skipIf(main is None, "needs the packages in requirements.txt")
class StorageStatusTests(unittest.TestCase):
    def status(self, content=None):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(main, "EVIDENCE", Path(folder)):
            if content is not None:
                (Path(folder) / ".state").mkdir()
                (Path(folder) / ".state" / "retention.json").write_text(content, encoding="utf-8")
            return main.storage_status()

    def test_cleanup_report_is_shown(self):
        status = self.status(json.dumps({"enabled": True, "keepDays": 30, "expiredFiles": 2, "expiredBytes": 9}))
        self.assertEqual((True, 2, 9), (status["cleanupEnabled"], status["expiredFiles"], status["expiredBytes"]))

    def test_unknown_state_never_claims_that_cleanup_is_on(self):
        for content in (None, "", "{broken", "[]", "null", "{}"):
            status = self.status(content)
            self.assertEqual((False, None, None, 30), (status["cleanupEnabled"], status["expiredFiles"],
                                                       status["expiredBytes"], status["retentionDays"]), content)


if __name__ == "__main__":
    unittest.main()
