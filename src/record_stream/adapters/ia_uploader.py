from __future__ import annotations

import logging
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

import httpx

logger = logging.getLogger("record_stream.ia_uploader")

IA_S3_BASE = "https://s3.us.archive.org"
DEFAULT_CREATOR = "Kick Recorder"
DEFAULT_COLLECTION = "opensource"
_SAFE_IDENT_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def build_identifier(
    prefix: str,
    file_path: Path,
    channel_slug: str = "",
    recorded_at: Optional[datetime] = None,
) -> str:
    if channel_slug:
        stamp = (recorded_at or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
        ident_prefix = prefix or "kick-stream"
        base = f"{ident_prefix}-{channel_slug}-{stamp}"
    else:
        base = f"{prefix}-{file_path.stem}" if prefix else file_path.stem
    cleaned = _SAFE_IDENT_RE.sub("-", base).strip("-._").lower()
    return cleaned[:100] or "record-stream-upload"


class InternetArchiveUploader:
    """Uploads completed recordings to Internet Archive via its S3-compatible API."""

    def __init__(
        self,
        access_key: str,
        secret_key: str,
        identifier_prefix: str = "",
        collection: str = "",
        delete_after_upload: bool = False,
        http_client_factory: Optional[Callable[[], httpx.Client]] = None,
    ) -> None:
        self.access_key = access_key.strip()
        self.secret_key = secret_key.strip()
        self.identifier_prefix = identifier_prefix.strip()
        self.collection = collection.strip() or DEFAULT_COLLECTION
        self.delete_after_upload = bool(delete_after_upload)
        self._client_factory = http_client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(30.0, write=None, read=120.0)))
        self._lock = threading.Lock()
        self._active_upload: Optional[dict] = None
        self._pending_count: int = 0

    @property
    def enabled(self) -> bool:
        return bool(self.access_key and self.secret_key)

    def get_status(self) -> Optional[dict]:
        with self._lock:
            if self._active_upload is None:
                return None
            return dict(self._active_upload)

    def _file_chunks(
        self,
        path: Path,
        chunk_size: int = 1024 * 1024,
        on_chunk: Optional[Callable[[int], None]] = None,
    ):
        sent = 0
        with path.open("rb") as fh:
            while True:
                chunk = fh.read(chunk_size)
                if not chunk:
                    break
                sent += len(chunk)
                if on_chunk is not None:
                    on_chunk(sent)
                yield chunk

    def upload_file(
        self,
        file_path: Path,
        title: str = "",
        channel_slug: str = "",
        source_url: str = "",
        recorded_at: Optional[datetime] = None,
    ) -> str:
        if not self.enabled:
            raise RuntimeError("Kredensial Internet Archive belum dikonfigurasi.")
        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError(f"File tidak ditemukan: {file_path}")

        dt = recorded_at or datetime.now(timezone.utc)
        identifier = build_identifier(
            self.identifier_prefix,
            file_path,
            channel_slug=channel_slug,
            recorded_at=dt,
        )
        filename = file_path.name
        total_bytes = file_path.stat().st_size
        url = f"{IA_S3_BASE}/{quote(identifier, safe='')}/{quote(filename, safe='')}"

        if channel_slug:
            item_title = f"Arsip Rekaman Kick Stream {channel_slug} - {dt.strftime('%d %B %Y')}"
            description = f"Pengunggahan otomatis hasil rekaman dari {source_url or f'https://kick.com/{channel_slug}'}."
        else:
            item_title = title or file_path.stem
            description = f"Pengunggahan otomatis hasil rekaman dari {source_url}." if source_url else ""

        headers = {
            "Authorization": f"LOW {self.access_key}:{self.secret_key}",
            "x-amz-auto-make-bucket": "1",
            "x-archive-meta-mediatype": "movies",
            "x-archive-meta-creator": DEFAULT_CREATOR,
            "x-archive-meta-date": dt.strftime("%Y-%m-%d"),
            "x-archive-meta-title": item_title[:200],
            "x-archive-meta-collection": self.collection,
            "x-archive-size-hint": str(total_bytes),
            "Content-Length": str(total_bytes),
        }
        if description:
            headers["x-archive-meta-description"] = description[:500]

        started_at = datetime.now(timezone.utc)
        with self._lock:
            self._active_upload = {
                "filename": filename,
                "channel_slug": channel_slug or "upload",
                "identifier": identifier,
                "uploaded_bytes": 0,
                "total_bytes": total_bytes,
                "uploaded_mb": 0.0,
                "total_mb": round(total_bytes / (1024**2), 2),
                "progress_pct": 0.0 if total_bytes > 0 else 100.0,
                "started_at": started_at.isoformat(),
                "duration_seconds": 0,
                "pending_files": self._pending_count,
            }

        def _on_chunk(sent: int) -> None:
            pct = round(min(100.0, (sent / total_bytes) * 100.0), 1) if total_bytes > 0 else 100.0
            elapsed = max(0, int((datetime.now(timezone.utc) - started_at).total_seconds()))
            with self._lock:
                if self._active_upload is not None and self._active_upload.get("filename") == filename:
                    self._active_upload["uploaded_bytes"] = sent
                    self._active_upload["uploaded_mb"] = round(sent / (1024**2), 2)
                    self._active_upload["progress_pct"] = pct
                    self._active_upload["duration_seconds"] = elapsed
                    self._active_upload["pending_files"] = self._pending_count

        logger.info("IA upload mulai: %s -> https://archive.org/details/%s", filename, identifier)
        try:
            with self._client_factory() as client:
                resp = client.put(url, headers=headers, content=self._file_chunks(file_path, on_chunk=_on_chunk))
            if resp.status_code >= 400:
                raise RuntimeError(f"IA upload gagal ({resp.status_code}): {resp.text[:300]}")
        finally:
            with self._lock:
                if self._active_upload is not None and self._active_upload.get("filename") == filename:
                    self._active_upload = None

        item_url = f"https://archive.org/details/{identifier}"
        logger.info("IA upload selesai: %s -> %s", filename, item_url)
        if self.delete_after_upload:
            file_path.unlink(missing_ok=True)
            logger.info("File lokal dihapus setelah upload IA: %s", filename)
        return item_url

    def enqueue_async(
        self,
        paths: list[Path],
        title: str = "",
        channel_slug: str = "",
        source_url: str = "",
        recorded_at: Optional[datetime] = None,
    ) -> Optional[threading.Thread]:
        if not self.enabled:
            return None
        targets = [p for p in paths if p and p.exists() and p.is_file()]
        if not targets:
            return None

        with self._lock:
            self._pending_count += len(targets)

        def _worker() -> None:
            for p in targets:
                try:
                    self.upload_file(
                        p,
                        title=title,
                        channel_slug=channel_slug,
                        source_url=source_url,
                        recorded_at=recorded_at,
                    )
                except Exception as exc:
                    logger.error("IA auto-upload gagal untuk %s: %s", p.name, exc)
                finally:
                    with self._lock:
                        self._pending_count = max(0, self._pending_count - 1)

        thread = threading.Thread(
            target=_worker,
            daemon=True,
            name=f"ia-upload-{targets[0].stem[:24]}",
        )
        thread.start()
        return thread
