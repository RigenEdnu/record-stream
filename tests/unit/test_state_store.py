from __future__ import annotations

import json

from record_stream.core.models import JobState, QueueItemStatus, VodQueueItem
from record_stream.core.state_store import StateStore


def test_default_presets_created(tmp_path):
    store = StateStore(tmp_path)
    state = store.load_monitor_state()
    slugs = [(c.slug, c.priority, c.enabled) for c in state.channels]
    assert slugs == [
        ("rezaauditore", 1, True),
        ("gimankladesh", 2, True),
    ]
    assert state.monitor_enabled is False


def test_atomic_save_and_reload(tmp_path):
    store = StateStore(tmp_path)
    state = store.load_monitor_state()
    state.monitor_enabled = True
    state.check_interval_seconds = 30
    store.save_monitor_state(state)

    raw = json.loads((tmp_path / "config_state.json").read_text(encoding="utf-8"))
    assert raw["monitor_enabled"] is True
    assert raw["check_interval_seconds"] == 30

    reloaded = store.load_monitor_state()
    assert reloaded.monitor_enabled is True
    assert reloaded.check_interval_seconds == 30


def test_startup_recovery_clears_interrupted_job_and_resets_queue(tmp_path):
    store = StateStore(tmp_path)
    state = store.load_monitor_state()
    state.monitor_enabled = True
    state.active_job_snapshot = {
        "job_id": "job1",
        "state": JobState.RECORDING.value,
        "channel_slug": "rezaauditore",
    }
    store.save_monitor_state(state)

    queue = [
        VodQueueItem(
            queue_id="q1",
            vod_url="https://kick.com/rezaauditore/videos/abc",
            channel_slug="rezaauditore",
            status=QueueItemStatus.DOWNLOADING,
        ),
        VodQueueItem(
            queue_id="q2",
            vod_url="https://kick.com/rezaauditore/videos/def",
            channel_slug="rezaauditore",
            status=QueueItemStatus.COMPLETED,
        ),
    ]
    store.save_queue(queue)

    report = store.run_startup_recovery()
    assert report.interrupted_job is not None
    assert report.interrupted_job["job_id"] == "job1"
    assert report.reset_queue_count == 1
    assert report.should_resume_monitor is True

    after_state = store.load_monitor_state()
    assert after_state.active_job_snapshot is None

    after_queue = store.load_queue()
    assert after_queue[0].status == QueueItemStatus.PENDING
    assert after_queue[1].status == QueueItemStatus.COMPLETED
