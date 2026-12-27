from __future__ import annotations

import shutil
import threading
import time

import pytest

from record_stream.core.config import AppSettings
from record_stream.core.coordinator import (
    ConflictError,
    InsufficientDiskError,
    WorkerCoordinator,
)
from record_stream.core.models import JobState
from record_stream.core.state_store import StateStore


def _make_coordinator(tmp_env_dirs, fake_runner, disk_probe=None) -> tuple[WorkerCoordinator, StateStore]:
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log", min_free_disk_gb=1.5)
    store = StateStore(data_dir)
    coord = WorkerCoordinator(settings=settings, store=store, process_runner=fake_runner, disk_probe=disk_probe)
    return coord, store


def test_disk_guard_rejects_when_low_free_space(tmp_env_dirs, fake_runner):
    low_disk = lambda _p: shutil._ntuple_diskusage(total=10 * 1024**3, used=9 * 1024**3, free=1024**3 // 2)
    coord, _ = _make_coordinator(tmp_env_dirs, fake_runner, disk_probe=low_disk)
    with pytest.raises(InsufficientDiskError):
        coord.start_live_job(
            channel_slug="rezaauditore",
            source_url="https://kick.com/rezaauditore",
            stream_url="https://kick.com/rezaauditore",
            quality="480p",
            output_format="mp4",
            channel_priority=1,
        )


def test_start_live_job_records_remuxes_and_cleans_snapshot(tmp_env_dirs, fake_runner, fake_disk_ok):
    coord, store = _make_coordinator(tmp_env_dirs, fake_runner, disk_probe=fake_disk_ok)
    job = coord.start_live_job(
        channel_slug="rezaauditore",
        source_url="https://kick.com/rezaauditore",
        stream_url="https://stream.example.com/reza.m3u8",
        quality="480p",
        output_format="mp4",
        channel_priority=1,
    )
    coord.wait_idle(timeout=3.0)
    assert job.mode == "live"
    assert len(fake_runner.remux_calls) == 1
    assert coord.active_job is None
    assert store.load_monitor_state().active_job_snapshot is None
    mp4_files = list(tmp_env_dirs[1].glob("*.mp4"))
    assert len(mp4_files) == 1
    ts_files = list(tmp_env_dirs[1].glob("*.ts"))
    assert len(ts_files) == 0


def test_preemption_stops_lower_priority_deletes_cancelled_file_and_starts_higher(tmp_env_dirs, fake_disk_ok):
    started_reza = threading.Event()
    gimank_ts_paths = []

    class SlowFakeRunner:
        def __init__(self):
            self.calls = []
            self.remux_calls = []

        def request_stop(self):
            return None

        def record_stream(self, stream_url, quality, output_ts, stop_event, mode="live", on_pid=None, on_quality=None, on_segment=None):
            self.calls.append((stream_url, quality, output_ts, mode))
            output_ts.parent.mkdir(parents=True, exist_ok=True)
            output_ts.write_bytes(b"data" * 50)
            if "gimank" in stream_url:
                gimank_ts_paths.append(output_ts)
                while not stop_event.is_set():
                    time.sleep(0.02)
                return True, [output_ts], None
            started_reza.set()
            return True, [output_ts], None

        def remux_to_mp4(self, ts_path, mp4_path):
            self.remux_calls.append((ts_path, mp4_path))
            mp4_path.write_bytes(ts_path.read_bytes())

    runner = SlowFakeRunner()
    coord, _ = _make_coordinator(tmp_env_dirs, runner, disk_probe=fake_disk_ok)
    coord.start_live_job(
        channel_slug="gimankladesh",
        source_url="https://kick.com/gimankladesh",
        stream_url="https://stream.example.com/gimank.m3u8",
        quality="480p",
        output_format="mp4",
        channel_priority=2,
    )
    deadline = time.monotonic() + 2.0
    while not gimank_ts_paths and time.monotonic() < deadline:
        time.sleep(0.01)
    assert gimank_ts_paths and gimank_ts_paths[0].exists()

    coord.preempt_and_start_live(
        channel_slug="rezaauditore",
        source_url="https://kick.com/rezaauditore",
        stream_url="https://stream.example.com/reza.m3u8",
        quality="480p",
        output_format="mp4",
        channel_priority=1,
    )
    assert started_reza.wait(timeout=3.0)
    coord.wait_idle(timeout=3.0)
    assert not gimank_ts_paths[0].exists()
    assert len(runner.remux_calls) == 1
    assert "rezaauditore" in runner.remux_calls[0][1].name


def test_manual_live_job_is_protected_from_auto_preemption(tmp_env_dirs, fake_disk_ok):
    class BlockingRunner:
        def request_stop(self):
            return None

        def record_stream(self, stream_url, quality, output_ts, stop_event, mode="live", on_pid=None, on_quality=None, on_segment=None):
            output_ts.write_bytes(b"data")
            while not stop_event.is_set():
                time.sleep(0.02)
            return True, [output_ts], None

        def remux_to_mp4(self, ts_path, mp4_path):
            mp4_path.write_bytes(b"data")

    coord, _ = _make_coordinator(tmp_env_dirs, BlockingRunner(), disk_probe=fake_disk_ok)
    coord.start_live_job(
        channel_slug="gimankladesh",
        source_url="https://kick.com/gimankladesh",
        stream_url="https://stream.example.com/gimank.m3u8",
        quality="480p",
        output_format="mp4",
        channel_priority=None,
    )
    assert not coord.should_preempt_for(1)
    with pytest.raises(ConflictError):
        coord.preempt_and_start_live(
            channel_slug="rezaauditore",
            source_url="https://kick.com/rezaauditore",
            stream_url="https://stream.example.com/reza.m3u8",
            quality="480p",
            output_format="mp4",
            channel_priority=1,
        )
    coord.stop_active_job()
    coord.wait_idle(timeout=3.0)
    assert coord.last_job is not None
    assert coord.last_job.state in (JobState.STOPPED, JobState.COMPLETED)


def test_vod_job_tracks_segment_progress_pct(tmp_env_dirs, fake_disk_ok):
    mid_progress: list[tuple[int, float | None]] = []
    done_progress = threading.Event()

    class ProgressRunner:
        def request_stop(self):
            return None

        def record_stream(self, stream_url, quality, output_ts, stop_event, mode="live", on_pid=None, on_quality=None, on_segment=None):
            output_ts.write_bytes(b"vod")
            if on_segment:
                on_segment(2)
                done_progress.wait(timeout=1.0)
                on_segment(4)
            return True, [output_ts], None

        def remux_to_mp4(self, ts_path, mp4_path):
            mp4_path.write_bytes(b"vod")

    coord, _ = _make_coordinator(tmp_env_dirs, ProgressRunner(), disk_probe=fake_disk_ok)
    coord.start_vod_job(
        channel_slug="rezaauditore",
        source_url="https://kick.com/rezaauditore/videos/1",
        stream_url="https://stream.example.com/vod.m3u8",
        quality="480p",
        output_format="mp4",
        total_segments=4,
    )
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        active = coord.active_job
        if active and active.completed_segments == 2:
            mid_progress.append((active.completed_segments, active.progress_pct))
            break
        time.sleep(0.01)
    done_progress.set()
    coord.wait_idle(timeout=3.0)

    assert mid_progress == [(2, 50.0)]
    assert coord.last_job is not None
    assert coord.last_job.completed_segments == 4
    assert coord.last_job.progress_pct == 100.0
