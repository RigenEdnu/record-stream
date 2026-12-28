from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobState(str, Enum):
    IDLE = "idle"
    RECORDING = "recording"
    REMUXING = "remuxing"
    COMPLETED = "completed"
    STOPPED = "stopped"
    PREEMPTED = "preempted"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class QueueItemStatus(str, Enum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    REMUXING = "remuxing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


OutputFormat = Literal["mp4", "ts"]
JobMode = Literal["live", "vod"]


class MonitoredChannelConfig(BaseModel):
    slug: str = Field(min_length=1, pattern=r"^[a-z0-9_-]+$")
    display_name: str = Field(min_length=1)
    priority: int = Field(ge=1)
    enabled: bool = True
    quality: str = "480p"
    output_format: OutputFormat = "mp4"


class MonitoredChannel(MonitoredChannelConfig):
    url: str
    is_live: bool = False
    last_checked_at: Optional[datetime] = None
    last_error: Optional[str] = None


class RecordingJob(BaseModel):
    job_id: str
    mode: JobMode
    channel_slug: str = Field(min_length=1)
    channel_priority: Optional[int] = Field(default=None, ge=1)
    source_url: str
    resolved_stream_url: Optional[str] = None
    title: str = ""
    requested_quality: str
    actual_quality: Optional[str] = None
    output_format: OutputFormat
    state: JobState = JobState.IDLE
    temp_ts_path: Optional[str] = None
    output_path: Optional[str] = None
    pid: Optional[int] = Field(default=None, gt=0)
    progress_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    completed_segments: int = Field(default=0, ge=0)
    total_segments: Optional[int] = Field(default=None, ge=1)
    split_parts: int = Field(default=1, ge=1, le=6)
    current_part: int = Field(default=1, ge=1)
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    error_message: Optional[str] = Field(default=None, max_length=500)


class VodItem(BaseModel):
    video_id: str = Field(min_length=1)
    channel_slug: str = Field(min_length=1)
    title: str = Field(min_length=1)
    duration_seconds: int = Field(default=0, ge=0)
    duration_label: str = "00:00"
    created_at: str = ""
    views: int = Field(default=0, ge=0)
    is_sub_only: bool = False
    thumbnail_url: Optional[str] = None
    vod_url: str
    recording_url: Optional[str] = None


class VodQueueItem(BaseModel):
    queue_id: str
    vod_url: str
    channel_slug: str = Field(min_length=1)
    title: str = "Kick VOD"
    quality: str = "480p"
    output_format: OutputFormat = "mp4"
    status: QueueItemStatus = QueueItemStatus.PENDING
    output_file: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class LocalRecording(BaseModel):
    filename: str
    size_bytes: int = Field(ge=0)
    size_mb: float = Field(ge=0.0)
    modified_at: datetime
    extension: OutputFormat
    is_active: bool = False


class MonitorState(BaseModel):
    monitor_enabled: bool = False
    paused_for_vod: bool = False
    check_interval_seconds: int = Field(default=45, ge=10)
    channels: list[MonitoredChannelConfig] = Field(default_factory=list)
    active_job_snapshot: Optional[dict] = None
