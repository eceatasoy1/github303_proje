"""Pydantic models matching API.md."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

QualityClass = Literal["good", "medium", "bad"]
PhotoStatus = Literal["processing", "done", "failed"]


class EventCreate(BaseModel):
    name: str = Field(min_length=1)
    date: dt.date | None = None
    location: str | None = None
    guest_count: int = Field(default=0, ge=0)


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: dt.date | None
    location: str | None
    guest_count: int


class PhotoOut(BaseModel):
    id: int
    event_id: int
    filename: str
    url: str
    thumbnail_url: str
    uploaded_at: dt.datetime
    status: PhotoStatus
    quality_class: QualityClass | None = None
    quality_score: float | None = None
    sharpness: float | None = None
    brightness: float | None = None
    faces: int | None = None
    width: int | None = None
    height: int | None = None
    error: str | None = None


class UploadFailure(BaseModel):
    filename: str
    error: str


class UploadResult(BaseModel):
    uploaded: list[PhotoOut]
    failed: list[UploadFailure]


class Deleted(BaseModel):
    deleted: bool = True


class HourCount(BaseModel):
    hour: str
    count: int


class RangeCount(BaseModel):
    range: str
    count: int


class QualityDistribution(BaseModel):
    good: int = 0
    medium: int = 0
    bad: int = 0


class StatsOut(BaseModel):
    photo_count: int
    video_count: int
    guest_count: int
    avg_quality: float
    quality_distribution: QualityDistribution
    uploads_by_hour: list[HourCount]
    score_histogram: list[RangeCount]
