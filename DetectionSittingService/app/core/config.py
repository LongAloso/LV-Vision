import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    model_path: str
    model_device: str
    model_image_size: int
    camera_service_url: str
    identity_url: str
    redis_url: str
    evidence_dir: Path
    internal_api_key: str
    jwt_key: str
    jwt_issuer: str
    jwt_audience: str
    stream_capacity: int
    track_keep_confidence: float
    track_new_confidence: float
    sitting_confirm_seconds: float
    sitting_repeat_seconds: float
    evidence_cleanup: str


settings = Settings(
    model_path=os.getenv("MODEL_PATH", "/models/model_openvino_model"),
    model_device=os.getenv("MODEL_DEVICE", "cpu"),
    model_image_size=int(os.getenv("MODEL_IMGSZ", "416")),
    camera_service_url=os.getenv("CAMERA_SERVICE_URL", "http://camera-service:5101").rstrip("/"),
    identity_url=os.getenv("IDENTITY_URL", "http://identityservice:5000").rstrip("/"),
    redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0"),
    evidence_dir=Path(os.getenv("EVIDENCE_DIR", "/data/evidence")).resolve(),
    internal_api_key=os.getenv("INTERNAL_API_KEY", ""),
    jwt_key=os.getenv("JWT_KEY", ""),
    jwt_issuer=os.getenv("JWT_ISSUER", ""),
    jwt_audience=os.getenv("JWT_AUDIENCE", ""),
    stream_capacity=int(os.getenv("STREAM_CAPACITY", "2")),
    track_keep_confidence=float(os.getenv("TRACK_KEEP_CONFIDENCE", "0.15")),
    track_new_confidence=float(os.getenv("TRACK_NEW_CONFIDENCE", "0.5")),
    sitting_confirm_seconds=float(os.getenv("SITTING_CONFIRM_SECONDS", "10")),
    sitting_repeat_seconds=float(os.getenv("SITTING_REPEAT_SECONDS", "600")),
    evidence_cleanup=os.getenv("EVIDENCE_CLEANUP", "list"),
)

