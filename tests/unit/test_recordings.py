from __future__ import annotations

import pytest

from record_stream.core.recordings import ActiveFileError, RecordingsService


def test_recordings_list_delete_and_active_guard(tmp_path):
    (tmp_path / "a.mp4").write_bytes(b"x" * 2048)
    (tmp_path / "b.ts").write_bytes(b"y" * 1024)
    (tmp_path / "ignore.txt").write_text("no")

    svc = RecordingsService(save_folder=tmp_path, get_active_filenames=lambda: {"a.mp4"})
    items, total_mb = svc.list_recordings()
    by_name = {i.filename: i for i in items}
    assert set(by_name.keys()) == {"a.mp4", "b.ts"}
    assert by_name["a.mp4"].is_active is True
    assert by_name["b.ts"].is_active is False
    assert total_mb >= 0.0

    with pytest.raises(ActiveFileError):
        svc.delete_recording("a.mp4")
    with pytest.raises(ActiveFileError):
        svc.get_download_path("a.mp4")
    with pytest.raises(ValueError):
        svc.delete_recording("../etc/passwd")

    freed_mb = svc.delete_recording("b.ts")
    assert freed_mb >= 0.0
    assert not (tmp_path / "b.ts").exists()
