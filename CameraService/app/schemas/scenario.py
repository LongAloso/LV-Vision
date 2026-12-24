from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import ApiModel


# One service judges every behaviour that needs body joints, so the AI runs once per frame.
POSE_DETECTOR = "http://detection-pose:8001/detect"


class Schedule(ApiModel):
    """Hours in Vietnamese time. Past midnight belongs to the day it started; equal times are 24 hours."""
    days: list[Annotated[int, Field(ge=1, le=7)]] = Field(min_length=1)  # 1 is Monday
    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    @field_validator("days")
    @classmethod
    def each_day_once(cls, days: list[int]) -> list[int]:
        return sorted(set(days))


class ScenarioWrite(ApiModel):
    camera_id: str
    behavior_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]+$", max_length=100)
    behavior_version: str = Field(default="v1", pattern=r"^v[1-9][0-9]*$")
    zone_id: str = Field(min_length=1, max_length=80)
    zone_polygon: list[tuple[float, float]] = Field(min_length=3)
    frame_width: int | None = Field(default=None, ge=1, le=16384)
    frame_height: int | None = Field(default=None, ge=1, le=16384)
    zone_mode: Literal["ANY", "ALL"] = "ANY"
    dwell_seconds: int | None = Field(default=None, ge=1, le=600)
    schedule: Schedule | None = None
    detector_url: str = Field(default=POSE_DETECTOR, pattern=r"^https?://", max_length=500)
    enabled: bool = True

    @field_validator("zone_polygon")
    @classmethod
    def valid_polygon(cls, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        if any(x < 0 or y < 0 for x, y in points):
            raise ValueError("Tọa độ vùng phải không âm")
        area2 = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]))
        if abs(area2) < 1e-6:
            raise ValueError("Vùng cần ít nhất ba điểm không thẳng hàng")
        return points

    @model_validator(mode="after")
    def zone_fits_its_picture(self):
        if (self.frame_width is None) != (self.frame_height is None):
            raise ValueError("Cần cả chiều rộng và chiều cao của hình")
        if self.frame_width and any(x > self.frame_width or y > self.frame_height for x, y in self.zone_polygon):
            raise ValueError("Vùng vượt ra ngoài hình")
        return self


class ScenarioRead(ScenarioWrite):
    id: str
    created_at: datetime

