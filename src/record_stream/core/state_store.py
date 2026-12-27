from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from record_stream.core.models import (
    JobState,
    MonitoredChannelConfig,
    MonitorState,
    QueueItemStatus,
    VodQueueItem,
    utc_now,
)


def default_channels() -> list[MonitoredChannelConfig]:
    return [
        MonitoredChannelConfig(
            slug="rezaauditore",
            display_name="rezaauditore",
            priority=1,
            enabled=True,
            quality="480p",
            output_format="mp4",
        ),
        MonitoredChannelConfig(
            slug="gimankladesh",
            display_name="gimankladesh",
            priority=2,
            enabled=True,
            quality="480p",
            output_format="mp4",
        ),
    ]


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass
class StartupRecoveryReport:
    interrupted_job: Optional[dict]
    reset_queue_count: int
    should_resume_monitor: bool


class StateStore:
    def __init__(self, data_dir: Path, default_interval_seconds: int = 45) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config_state.json"
        self.queue_path = self.data_dir / "queue_state.json"
        self._default_interval = max(10, int(default_interval_seconds))

    def load_monitor_state(self) -> MonitorState:
        if not self.config_path.exists():
            state = MonitorState(
                monitor_enabled=False,
                check_interval_seconds=self._default_interval,
                channels=default_channels(),
            )
            self.save_monitor_state(state)
            return state
        raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        state = MonitorState.model_validate(raw)
        if not state.channels:
            state.channels = default_channels()
        return state

    def save_monitor_state(self, state: MonitorState) -> None:
        data = state.model_dump(mode="json")
        data["paused_for_vod"] = False
        atomic_write_json(self.config_path, data)

    def load_queue(self) -> list[VodQueueItem]:
        if not self.queue_path.exists():
            return []
        raw = json.loads(self.queue_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [VodQueueItem.model_validate(item) for item in raw]

    def save_queue(self, items: list[VodQueueItem]) -> None:
        payload = [item.model_dump(mode="json") for item in items]
        atomic_write_json(self.queue_path, payload)

    def run_startup_recovery(self) -> StartupRecoveryReport:
        state = self.load_monitor_state()
        interrupted_job: Optional[dict] = None
        if state.active_job_snapshot and state.active_job_snapshot.get("state") in (
            JobState.RECORDING.value,
            JobState.REMUXING.value,
        ):
            interrupted_job = dict(state.active_job_snapshot)
            state.active_job_snapshot = None
            self.save_monitor_state(state)

        queue = self.load_queue()
        reset_count = 0
        now = utc_now()
        for item in queue:
            if item.status in (QueueItemStatus.DOWNLOADING, QueueItemStatus.REMUXING):
                item.status = QueueItemStatus.PENDING
                item.updated_at = now
                reset_count += 1
        if reset_count:
            self.save_queue(queue)

        return StartupRecoveryReport(
            interrupted_job=interrupted_job,
            reset_queue_count=reset_count,
            should_resume_monitor=bool(state.monitor_enabled),
        )
