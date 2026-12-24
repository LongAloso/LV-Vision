from sqlalchemy import text

from app.core.security import decrypt_rtsp, encrypt_rtsp
from app.infrastructure.db.models import Base
from app.schemas.scenario import POSE_DETECTOR
from app.infrastructure.db.session import engine


def initialize() -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE SCHEMA IF NOT EXISTS camera"))
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE camera.cameras ALTER COLUMN rtsp_url TYPE TEXT"))
        for column in ("dwell_seconds INTEGER", "frame_width INTEGER", "frame_height INTEGER", "schedule JSON"):
            connection.execute(text(f"ALTER TABLE camera.scenarios ADD COLUMN IF NOT EXISTS {column}"))
        # The detector was called detection-sitting until December 2026.
        connection.execute(text("UPDATE camera.scenarios SET detector_url = :new WHERE detector_url = :old"),
                           {"new": POSE_DETECTOR, "old": "http://detection-sitting:8001/detect"})
        for camera_id, value in connection.execute(text("SELECT id, rtsp_url FROM camera.cameras")).all():
            if value.startswith("enc:v1:"):
                decrypt_rtsp(value)
            else:
                connection.execute(
                    text("UPDATE camera.cameras SET rtsp_url=:url WHERE id=:id"),
                    {"id": camera_id, "url": encrypt_rtsp(value)},
                )

