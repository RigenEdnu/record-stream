from __future__ import annotations

import threading
import time

from record_stream.adapters.kick_client import ChannelLiveInfo
from record_stream.core.config import AppSettings
from record_stream.core.coordinator import WorkerCoordinator
from record_stream.core.monitor import MonitorService
from record_stream.core.state_store import StateStore


def test_monitor_selects_highest_priority_live_channel(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log")
    store = StateStore(data_dir)
    coord = WorkerCoordinator(settings=settings, store=store, process_runner=fake_runner, disk_probe=fake_disk_ok)
    monitor = MonitorService(store=store, kick_client=fake_kick, coordinator=coord)

    fake_kick.channels["rezaauditore"] = ChannelLiveInfo(
        slug="rezaauditore",
        channel_id=1,
        is_live=True,
        title="Reza Live",
        playback_url="https://stream.example.com/reza.m3u8",
    )
    fake_kick.channels["gimankladesh"] = ChannelLiveInfo(
        slug="gimankladesh",
        channel_id=2,
        is_live=True,
        title="Gimank Live",
        playback_url="https://stream.example.com/gimank.m3u8",
    )

    monitor.scan_once()
    coord.wait_idle(timeout=3.0)
    assert len(fake_runner.calls) == 1
    assert fake_runner.calls[0][0] == "https://stream.example.com/reza.m3u8"


def test_monitor_respects_disabled_channel_toggle(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log")
    store = StateStore(data_dir)
    state = store.load_monitor_state()
    for ch in state.channels:
        if ch.slug == "rezaauditore":
            ch.enabled = False
    store.save_monitor_state(state)

    coord = WorkerCoordinator(settings=settings, store=store, process_runner=fake_runner, disk_probe=fake_disk_ok)
    monitor = MonitorService(store=store, kick_client=fake_kick, coordinator=coord)

    fake_kick.channels["rezaauditore"] = ChannelLiveInfo(
        slug="rezaauditore",
        channel_id=1,
        is_live=True,
        title="Reza Live",
        playback_url="https://stream.example.com/reza.m3u8",
    )
    fake_kick.channels["gimankladesh"] = ChannelLiveInfo(
        slug="gimankladesh",
        channel_id=2,
        is_live=True,
        title="Gimank Live",
        playback_url="https://stream.example.com/gimank.m3u8",
    )

    monitor.scan_once()
    coord.wait_idle(timeout=3.0)
    assert len(fake_runner.calls) == 1
    assert fake_runner.calls[0][0] == "https://stream.example.com/gimank.m3u8"


def test_monitor_preempts_gimankladesh_when_rezaauditore_goes_live(tmp_env_dirs, fake_kick, fake_disk_ok):
    reza_started = threading.Event()
    gimank_started = threading.Event()

    class BlockingRunner:
        def __init__(self):
            self.order = []

        def request_stop(self):
            return None

        def record_stream(self, stream_url, quality, output_ts, stop_event, mode="live", on_pid=None, on_quality=None, on_segment=None):
            self.order.append(stream_url)
            output_ts.write_bytes(b"ts")
            if "gimank" in stream_url:
                gimank_started.set()
                while not stop_event.is_set():
                    time.sleep(0.02)
                return True, [output_ts], None
            reza_started.set()
            return True, [output_ts], None

        def remux_to_mp4(self, ts_path, mp4_path):
            mp4_path.write_bytes(ts_path.read_bytes())

    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log")
    store = StateStore(data_dir)
    runner = BlockingRunner()
    coord = WorkerCoordinator(settings=settings, store=store, process_runner=runner, disk_probe=fake_disk_ok)
    monitor = MonitorService(store=store, kick_client=fake_kick, coordinator=coord)

    fake_kick.channels["gimankladesh"] = ChannelLiveInfo(
        slug="gimankladesh",
        channel_id=2,
        is_live=True,
        title="Gimank Live",
        playback_url="https://stream.example.com/gimank.m3u8",
    )
    monitor.scan_once()
    assert gimank_started.wait(timeout=2.0)

    fake_kick.channels["rezaauditore"] = ChannelLiveInfo(
        slug="rezaauditore",
        channel_id=1,
        is_live=True,
        title="Reza Live",
        playback_url="https://stream.example.com/reza.m3u8",
    )
    monitor.scan_once()
    assert reza_started.wait(timeout=3.0)
    coord.wait_idle(timeout=3.0)
    assert runner.order == [
        "https://stream.example.com/gimank.m3u8",
        "https://stream.example.com/reza.m3u8",
    ]
