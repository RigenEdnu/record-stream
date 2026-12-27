from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path
from typing import Optional

from record_stream.adapters.kick_client import KickClient
from record_stream.core.coordinator import ConflictError, InsufficientDiskError, WorkerCoordinator
from record_stream.core.models import (
    JobState,
    OutputFormat,
    QueueItemStatus,
    VodQueueItem,
    utc_now,
)
from record_stream.core.state_store import StateStore
from record_stream.core.validators import normalize_kick_target

logger = logging.getLogger("record_stream.queue")


class VodQueueRunner:
    def __init__(
        self,
        store: StateStore,
        kick_client: KickClient,
        coordinator: WorkerCoordinator,
    ) -> None:
        self.store = store
        self.kick_client = kick_client
        self.coordinator = coordinator
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def list_items(self) -> list[VodQueueItem]:
        with self._lock:
            return self.store.load_queue()

    def summary(self) -> dict[str, int]:
        items = self.list_items()
        return {
            "pending": sum(1 for i in items if i.status == QueueItemStatus.PENDING),
            "running": sum(
                1 for i in items if i.status in (QueueItemStatus.DOWNLOADING, QueueItemStatus.REMUXING)
            ),
            "completed": sum(1 for i in items if i.status == QueueItemStatus.COMPLETED),
            "failed": sum(1 for i in items if i.status == QueueItemStatus.FAILED),
        }

    def submit(
        self,
        raw_items: list[dict],
        quality: str = "480p",
        output_format: OutputFormat = "mp4",
    ) -> list[VodQueueItem]:
        if not raw_items:
            raise ValueError("Daftar VOD kosong.")

        self.coordinator.check_disk_space()
        active = self.coordinator.active_job
        if active is not None and active.mode == "live":
            raise ConflictError(f"Sedang merekam live channel {active.channel_slug}.")

        new_items: list[VodQueueItem] = []
        now = utc_now()
        for entry in raw_items:
            vod_url = normalize_kick_target(str(entry.get("vod_url") or ""), "vod")
            slug = str(entry.get("channel_slug") or "direct").strip().lower() or "direct"
            title = str(entry.get("title") or "Kick VOD").strip() or "Kick VOD"
            new_items.append(
                VodQueueItem(
                    queue_id=uuid.uuid4().hex[:10],
                    vod_url=vod_url,
                    channel_slug=slug,
                    title=title,
                    quality=quality or "480p",
                    output_format=output_format,
                    status=QueueItemStatus.PENDING,
                    created_at=now,
                    updated_at=now,
                )
            )

        with self._lock:
            items = self.store.load_queue()
            items.extend(new_items)
            self.store.save_queue(items)

        self.ensure_running()
        return new_items

    def delete_item(self, queue_id: str) -> bool:
        with self._lock:
            items = self.store.load_queue()
            target = next((i for i in items if i.queue_id == queue_id), None)
            if target is None:
                return False
            if target.status in (QueueItemStatus.DOWNLOADING, QueueItemStatus.REMUXING):
                raise ConflictError("Item antrean sedang berjalan dan tidak dapat dihapus.")
            remaining = [i for i in items if i.queue_id != queue_id]
            self.store.save_queue(remaining)
            return True

    def clear_finished(self) -> int:
        with self._lock:
            items = self.store.load_queue()
            kept = [
                i
                for i in items
                if i.status in (QueueItemStatus.PENDING, QueueItemStatus.DOWNLOADING, QueueItemStatus.REMUXING)
            ]
            removed = len(items) - len(kept)
            self.store.save_queue(kept)
            return removed

    def ensure_running(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            if not any(i.status == QueueItemStatus.PENDING for i in self.store.load_queue()):
                return
            self.coordinator.set_paused_for_vod(True)
            self._thread = threading.Thread(target=self._run_loop, daemon=True, name="vod-queue")
            self._thread.start()

    def wait_idle(self, timeout: float = 10.0) -> bool:
        with self._lock:
            thread = self._thread
        if thread is None:
            return True
        thread.join(timeout=timeout)
        return not thread.is_alive()

    def _update_item(self, queue_id: str, **fields) -> None:
        with self._lock:
            items = self.store.load_queue()
            for item in items:
                if item.queue_id == queue_id:
                    for key, value in fields.items():
                        setattr(item, key, value)
                    item.updated_at = utc_now()
                    break
            self.store.save_queue(items)

    def _next_pending(self) -> Optional[VodQueueItem]:
        with self._lock:
            items = self.store.load_queue()
            return next((i for i in items if i.status == QueueItemStatus.PENDING), None)

    def _run_loop(self) -> None:
        try:
            while True:
                item = self._next_pending()
                if item is None:
                    break
                self._update_item(item.queue_id, status=QueueItemStatus.DOWNLOADING, error_message=None)
                try:
                    stream_url = self.kick_client.resolve_vod_stream_url(item.vod_url)
                    total_segments = (
                        self.kick_client.get_vod_total_segments(stream_url, item.quality)
                        if hasattr(self.kick_client, "get_vod_total_segments")
                        else None
                    )
                    finished = self.coordinator.start_vod_job(
                        channel_slug=item.channel_slug,
                        source_url=item.vod_url,
                        stream_url=stream_url,
                        quality=item.quality,
                        output_format=item.output_format,
                        title=item.title,
                        wait=True,
                        total_segments=total_segments,
                    )
                    if finished.state == JobState.COMPLETED and finished.output_path:
                        self._update_item(
                            item.queue_id,
                            status=QueueItemStatus.COMPLETED,
                            output_file=Path(finished.output_path).name,
                            error_message=None,
                        )
                    elif finished.state == JobState.STOPPED:
                        self._update_item(
                            item.queue_id,
                            status=QueueItemStatus.CANCELLED,
                            error_message="Dihentikan oleh pengguna.",
                        )
                    else:
                        self._update_item(
                            item.queue_id,
                            status=QueueItemStatus.FAILED,
                            error_message=finished.error_message or "Gagal mengunduh VOD.",
                        )
                except (ConflictError, InsufficientDiskError, Exception) as exc:
                    logger.warning("Gagal memproses antrean VOD %s: %s", item.queue_id, exc)
                    self._update_item(
                        item.queue_id,
                        status=QueueItemStatus.FAILED,
                        error_message=str(exc)[:500],
                    )
        finally:
            self.coordinator.set_paused_for_vod(False)
