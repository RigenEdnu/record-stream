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

    @classmethod
    def from_env(cls) -> AppSettings:
        data_dir = Path(os.getenv("DATA_DIR", "./data"))
        default_log = data_dir / "app.log"
        raw_secret = os.getenv("APP_SECRET", "")
        return cls(
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8000")),
            data_dir=data_dir,
            save_folder=Path(os.getenv("SAVE_FOLDER", "./recordings")),
            log_file=Path(os.getenv("LOG_FILE", str(default_log))),
            check_interval_seconds=int(os.getenv("CHECK_INTERVAL", "45")),
            min_free_disk_gb=float(os.getenv("MIN_FREE_DISK_GB", "1.5")),
            app_pin=os.getenv("APP_PIN", ""),
            app_user=os.getenv("APP_USER", "admin") or "admin",
            app_secret=raw_secret or secrets.token_hex(32),
        )
