from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from record_stream.core.models import LocalRecording
from record_stream.core.validators import ALLOWED_RECORDING_EXTS, resolve_safe_recording_path


class ActiveFileError(RuntimeError):
    """Raised when attempting to delete or download a file currently written by a worker."""


class RecordingsService:
    def __init__(
        self,
        save_folder: Path,
        get_active_filenames: Callable[[], set[str]],
    ) -> None:
        self.save_folder = Path(save_folder)
        self._get_active_filenames = get_active_filenames

    def list_recordings(self) -> tuple[list[LocalRecording], float]:
        self.save_folder.mkdir(parents=True, exist_ok=True)
        active = self._get_active_filenames()
        items: list[LocalRecording] = []
        total_bytes = 0

        for path in self.save_folder.iterdir():
            if not path.is_file():
                continue
            ext = path.suffix.lower()
            if ext not in ALLOWED_RECORDING_EXTS:
                continue
            stat = path.stat()
            total_bytes += stat.st_size
            items.append(
                LocalRecording(
                    filename=path.name,
                    size_bytes=stat.st_size,
                    size_mb=round(stat.st_size / (1024**2), 2),
                    modified_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                    extension="mp4" if ext == ".mp4" else "ts",
                    is_active=path.name in active,
                )
            )

        items.sort(key=lambda r: r.modified_at, reverse=True)
        return items, round(total_bytes / (1024**2), 2)

    def get_download_path(self, filename: str) -> Path:
        target = resolve_safe_recording_path(self.save_folder, filename)
        if target.name in self._get_active_filenames():
            raise ActiveFileError("File sedang aktif ditulis dan belum dapat diunduh.")
        if not target.exists():
            raise FileNotFoundError(f"File '{target.name}' tidak ditemukan.")
        return target

    def delete_recording(self, filename: str) -> float:
        target = resolve_safe_recording_path(self.save_folder, filename)
        if target.name in self._get_active_filenames():
            raise ActiveFileError("File sedang aktif ditulis dan tidak dapat dihapus.")
        if not target.exists():
            raise FileNotFoundError(f"File '{target.name}' tidak ditemukan.")
        freed_mb = round(target.stat().st_size / (1024**2), 2)
        target.unlink()
        return freed_mb
