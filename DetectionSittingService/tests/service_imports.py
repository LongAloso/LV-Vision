"""Let unit tests import service modules without the AI model, and keep evidence in a temp folder."""

import atexit
import importlib.util
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
EVIDENCE = tempfile.mkdtemp(prefix="lv-evidence-test-")
os.environ["EVIDENCE_DIR"] = EVIDENCE
atexit.register(shutil.rmtree, EVIDENCE, ignore_errors=True)

MISSING = [name for name in ("cv2", "redis", "fastapi", "httpx") if importlib.util.find_spec(name) is None]
SKIP_REASON = "needs DetectionSittingService/requirements.txt; missing: " + ", ".join(MISSING)

if importlib.util.find_spec("ultralytics") is None:
    sys.modules["ultralytics"] = types.SimpleNamespace(YOLO=object)
