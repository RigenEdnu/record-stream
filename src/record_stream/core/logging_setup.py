from __future__ import annotations

import logging
import re
from collections import deque
from logging.handlers import RotatingFileHandler
from pathlib import Path

SPAM_PATTERNS = (
    re.compile(r"\[download\]\s+\d"),
    re.compile(r"frame=\s*\d+"),
    re.compile(r"size=\s*\d+kB\s+time="),
    re.compile(r"Opening 'https?://.*segment", re.IGNORECASE),
    re.compile(r"Added segment \d+"),
)


def is_spam_line(line: str) -> bool:
    return any(p.search(line) for p in SPAM_PATTERNS)


def setup_logging(log_file: Path, level: int = logging.INFO) -> logging.Logger:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("record_stream")
    logger.setLevel(level)
    if not any(isinstance(h, RotatingFileHandler) and Path(h.baseFilename) == log_file.resolve() for h in logger.handlers):
        handler = RotatingFileHandler(
            log_file,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        logger.addHandler(handler)
    return logger


def read_filtered_logs(log_file: Path, lines: int = 100) -> list[str]:
    limit = max(10, min(int(lines), 300))
    if not log_file.exists():
        return []
    kept: deque[str] = deque(maxlen=limit)
    with log_file.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if line and not is_spam_line(line):
                kept.append(line)
    return list(kept)
