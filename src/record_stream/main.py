from __future__ import annotations

import uvicorn

from record_stream.core.config import AppSettings


def main() -> None:
    cfg = AppSettings.from_env()
    uvicorn.run("record_stream.web.app:app", host=cfg.host, port=cfg.port, reload=False)


if __name__ == "__main__":
    main()
