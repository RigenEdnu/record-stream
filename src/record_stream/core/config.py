from __future__ import annotations

import os
import secrets
from pathlib import Path
from pydantic import BaseModel, Field


class AppSettings(BaseModel):
    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1, le=65535)
    data_dir: Path = Path("./data")
    save_folder: Path = Path("./recordings")
    log_file: Path = Path("./data/app.log")
    check_interval_seconds: int = Field(default=45, ge=10)
    min_free_disk_gb: float = Field(default=1.5, ge=0.2)
    app_pin: str = ""
    app_user: str = "admin"
    app_secret: str = ""
    cookie_secure: bool = False
    enable_api_docs: bool = False
    ia_access_key: str = ""
    ia_secret_key: str = ""
    ia_identifier_prefix: str = ""
    ia_collection: str = ""
    ia_delete_after_upload: bool = False

    @classmethod
    def from_env(cls) -> AppSettings:
        data_dir = Path(os.getenv("DATA_DIR", "./data"))
        default_log = data_dir / "app.log"
        raw_secret = os.getenv("APP_SECRET", "")
        raw_delete = os.getenv("IA_DELETE_AFTER_UPLOAD", "").strip().lower()
        raw_cookie_secure = os.getenv("COOKIE_SECURE", "").strip().lower()
        raw_enable_docs = os.getenv("ENABLE_API_DOCS", "").strip().lower()
        app_pin = os.getenv("APP_PIN", "")
        raw_host = os.getenv("HOST", "").strip()
        # Secure default: bind to loopback when APP_PIN is unset unless HOST is explicitly set
        host = raw_host or ("0.0.0.0" if app_pin else "127.0.0.1")
        return cls(
            host=host,
            port=int(os.getenv("PORT", "8000")),
            data_dir=data_dir,
            save_folder=Path(os.getenv("SAVE_FOLDER", "./recordings")),
            log_file=Path(os.getenv("LOG_FILE", str(default_log))),
            check_interval_seconds=int(os.getenv("CHECK_INTERVAL", "45")),
            min_free_disk_gb=float(os.getenv("MIN_FREE_DISK_GB", "1.5")),
            app_pin=app_pin,
            app_user=os.getenv("APP_USER", "admin") or "admin",
            app_secret=raw_secret or secrets.token_hex(32),
            cookie_secure=raw_cookie_secure in {"1", "true", "yes", "on"},
            enable_api_docs=raw_enable_docs in {"1", "true", "yes", "on"},
            ia_access_key=os.getenv("IA_ACCESS_KEY", "").strip(),
            ia_secret_key=os.getenv("IA_SECRET_KEY", "").strip(),
            ia_identifier_prefix=os.getenv("IA_IDENTIFIER_PREFIX", "").strip(),
            ia_collection=os.getenv("IA_COLLECTION", "").strip(),
            ia_delete_after_upload=raw_delete in {"1", "true", "yes", "on"},
        )
