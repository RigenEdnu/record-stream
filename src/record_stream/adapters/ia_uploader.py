from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

import httpx

logger = logging.getLogger("record_stream.ia_uploader")

IA_S3_BASE = "https://s3.us.archive.org"
_SAFE_IDENT_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def build_identifier(prefix: str, file_path: Path) -> str:
    base = f"{prefix}-{file_path.stem}" if prefix else file_path.stem
    cleaned = _SAFE_IDENT_RE.sub("-", base).strip("-._")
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
        self.collection = collection.strip()
        self.delete_after_upload = bool(delete_after_upload)
        self._client_factory = http_client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(30.0, write=None, read=120.0)))

    @property
    def enabled(self) -> bool:
        return bool(self.access_key and self.secret_key)

    def _file_chunks(self, path: Path, chunk_size: int = 1024 * 1024):
        with path.open("rb") as fh:
            while True:
                chunk = fh.read(chunk_size)
                if not chunk:
                    break
                yield chunk

    def upload_file(self, file_path: Path, title: str = "") -> str:
        if not self.enabled:
            raise RuntimeError("Kredensial Internet Archive belum dikonfigurasi.")
        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError(f"File tidak ditemukan: {file_path}")

        identifier = build_identifier(self.identifier_prefix, file_path)
        filename = file_path.name
        url = f"{IA_S3_BASE}/{quote(identifier, safe='')}/{quote(filename, safe='')}"

        headers = {
            "Authorization": f"LOW {self.access_key}:{self.secret_key}",
            "x-amz-auto-make-bucket": "1",
            "x-archive-meta-mediatype": "movies",
            "x-archive-meta-title": (title or file_path.stem)[:200],
            "x-archive-size-hint": str(file_path.stat().st_size),
            "Content-Length": str(file_path.stat().st_size),
        }
        if self.collection:
            headers["x-archive-meta-collection"] = self.collection

        logger.info("IA upload mulai: %s -> https://archive.org/details/%s", filename, identifier)
        with self._client_factory() as client:
            resp = client.put(url, headers=headers, content=self._file_chunks(file_path))
        if resp.status_code >= 400:
            raise RuntimeError(f"IA upload gagal ({resp.status_code}): {resp.text[:300]}")

        item_url = f"https://archive.org/details/{identifier}"
        logger.info("IA upload selesai: %s -> %s", filename, item_url)
        if self.delete_after_upload:
            file_path.unlink(missing_ok=True)
            logger.info("File lokal dihapus setelah upload IA: %s", filename)
        return item_url

    def enqueue_async(self, paths: list[Path], title: str = "") -> Optional[threading.Thread]:
        if not self.enabled:
            return None
        targets = [p for p in paths if p and p.exists() and p.is_file()]
        if not targets:
            return None

        def _worker() -> None:
            for p in targets:
                try:
                    self.upload_file(p, title=title)
                except Exception as exc:
                    logger.error("IA auto-upload gagal untuk %s: %s", p.name, exc)

        thread = threading.Thread(
            target=_worker,
            daemon=True,
            name=f"ia-upload-{targets[0].stem[:24]}",
        )
        thread.start()
        return thread
