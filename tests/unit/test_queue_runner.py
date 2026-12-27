from __future__ import annotations

import pytest

from record_stream.core.coordinator import ConflictError, WorkerCoordinator
from record_stream.core.config import AppSettings
from record_stream.core.models import QueueItemStatus, VodQueueItem
from record_stream.core.queue_runner import VodQueueRunner
from record_stream.core.state_store import StateStore


def test_queue_runner_executes_serial_and_pauses_unpauses_monitor(
    tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok
):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log")
    store = StateStore(data_dir)
    coord = WorkerCoordinator(settings=settings, store=store, process_runner=fake_runner, disk_probe=fake_disk_ok)
    qr = VodQueueRunner(store=store, kick_client=fake_kick, coordinator=coord)

    seen_paused = []
    orig_record = fake_runner.record_stream

    def wrapped_record(*args, **kwargs):
        seen_paused.append(coord.paused_for_vod)
        return orig_record(*args, **kwargs)

    fake_runner.record_stream = wrapped_record

    added = qr.submit(
        [
            {"vod_url": "https://kick.com/rezaauditore/videos/v1", "title": "VOD 1", "channel_slug": "rezaauditore"},
            {"vod_url": "https://kick.com/gimankladesh/videos/v2", "title": "VOD 2", "channel_slug": "gimankladesh"},
        ],
        quality="480p",
        output_format="mp4",
    )
    assert len(added) == 2
    qr.wait_idle(timeout=5.0)
    assert seen_paused == [True, True]
    assert coord.paused_for_vod is False
    items = qr.list_items()
    assert [i.status for i in items] == [QueueItemStatus.COMPLETED, QueueItemStatus.COMPLETED]


def test_queue_runner_isolates_item_failure(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log")
    store = StateStore(data_dir)
    coord = WorkerCoordinator(settings=settings, store=store, process_runner=fake_runner, disk_probe=fake_disk_ok)
    qr = VodQueueRunner(store=store, kick_client=fake_kick, coordinator=coord)

    fake_kick.resolved_urls["https://kick.com/rezaauditore/videos/bad"] = "https://stream.example.com/bad.m3u8"
    fake_runner.should_fail_urls.add("https://stream.example.com/bad.m3u8")

    qr.submit(
        [
            {"vod_url": "https://kick.com/rezaauditore/videos/bad", "title": "Bad VOD", "channel_slug": "rezaauditore"},
            {"vod_url": "https://kick.com/rezaauditore/videos/good", "title": "Good VOD", "channel_slug": "rezaauditore"},
        ],
        quality="480p",
        output_format="mp4",
    )
    qr.wait_idle(timeout=5.0)
    items = qr.list_items()
    assert items[0].status == QueueItemStatus.FAILED
    assert items[1].status == QueueItemStatus.COMPLETED
    assert coord.paused_for_vod is False


def test_queue_submit_rejected_when_live_recording_active(tmp_env_dirs, fake_kick, fake_disk_ok):
    import time

    class BlockingRunner:
        def request_stop(self):
            return None

        def record_stream(self, stream_url, quality, output_ts, stop_event, mode="live", on_pid=None, on_quality=None, on_segment=None):
            output_ts.write_bytes(b"live")
            while not stop_event.is_set():
                time.sleep(0.02)
            return True, [output_ts], None

        def remux_to_mp4(self, ts_path, mp4_path):
            mp4_path.write_bytes(b"live")

    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log")
    store = StateStore(data_dir)
    coord = WorkerCoordinator(settings=settings, store=store, process_runner=BlockingRunner(), disk_probe=fake_disk_ok)
    qr = VodQueueRunner(store=store, kick_client=fake_kick, coordinator=coord)

    coord.start_live_job(
        channel_slug="rezaauditore",
        source_url="https://kick.com/rezaauditore",
        stream_url="https://stream.example.com/reza.m3u8",
        quality="480p",
        output_format="mp4",
        channel_priority=1,
    )
    with pytest.raises(ConflictError):
        qr.submit(
            [{"vod_url": "https://kick.com/rezaauditore/videos/v1", "title": "VOD", "channel_slug": "rezaauditore"}],
            quality="480p",
            output_format="mp4",
        )
    coord.stop_active_job()
    coord.wait_idle(timeout=3.0)
