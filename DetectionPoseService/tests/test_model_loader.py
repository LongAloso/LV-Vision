import unittest
from unittest import mock

from service_imports import MISSING, SKIP_REASON

if not MISSING:
    from app.inference import model_loader


@unittest.skipIf(MISSING, SKIP_REASON)
class ModelLoaderTests(unittest.TestCase):
    def test_model_is_opened_for_poses(self):
        """A converted model opened without the task looks for objects and never finds a person."""
        with mock.patch.object(model_loader, "YOLO") as yolo:
            model_loader.PoseModel()
        self.assertEqual("pose", yolo.call_args.kwargs.get("task"))


if __name__ == "__main__":
    unittest.main()
