from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from record_stream.adapters.ia_uploader import InternetArchiveUploader
from record_stream.adapters.kick_client import KickClient
from record_stream.adapters.process_runner import ProcessRunner
from record_stream.core.config import AppSettings
from record_stream.core.coordinator import WorkerCoordinator
from record_stream.core.logging_setup import setup_logging
from record_stream.core.monitor import MonitorService
from record_stream.core.queue_runner import VodQueueRunner
from record_stream.core.recordings import RecordingsService
from record_stream.core.state_store import StateStore
from record_stream.web.auth import PinAuthManager
from record_stream.web.routes import router as api_router

STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    settings: Optional[AppSettings] = None,
    kick_client: Optional[KickClient] = None,
    process_runner: Optional[ProcessRunner] = None,
    disk_probe: Optional[Callable[[Path], object]] = None,
) -> FastAPI:
    cfg = settings or AppSettings.from_env()
    logger = setup_logging(cfg.log_file)

    store = StateStore(cfg.data_dir, default_interval_seconds=cfg.check_interval_seconds)
    kick = kick_client or KickClient()
    runner = process_runner or ProcessRunner()
    ia_uploader = InternetArchiveUploader(
        access_key=cfg.ia_access_key,
        secret_key=cfg.ia_secret_key,
        identifier_prefix=cfg.ia_identifier_prefix,
        collection=cfg.ia_collection,
        delete_after_upload=cfg.ia_delete_after_upload,
    )
    coordinator = WorkerCoordinator(
        settings=cfg,
        store=store,
        process_runner=runner,
        disk_probe=disk_probe,
        ia_uploader=ia_uploader,
    )
    monitor = MonitorService(store=store, kick_client=kick, coordinator=coordinator)
    queue_runner = VodQueueRunner(store=store, kick_client=kick, coordinator=coordinator)
    recordings = RecordingsService(
        save_folder=cfg.save_folder,
        get_active_filenames=lambda: coordinator.active_filenames,
    )
    auth = PinAuthManager(cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        report = store.run_startup_recovery()
        if report.interrupted_job:
            logger.warning("Startup recovery: sesi terinterupsi dibersihkan (%s).", report.interrupted_job)
        if report.reset_queue_count:
            logger.warning("Startup recovery: %d item antrean direset ke pending.", report.reset_queue_count)
        if report.should_resume_monitor:
            try:
                monitor.start()
            except ValueError as exc:
                logger.warning("Auto-resume monitor dilewati: %s", exc)
        yield
        was_monitor_enabled = store.load_monitor_state().monitor_enabled
        monitor.stop(stop_recording=True)
        coordinator.wait_idle(timeout=5.0)
        # Reload after worker exits so active_job_snapshot is not overwritten with stale state
        if was_monitor_enabled:
            latest_state = store.load_monitor_state()
            latest_state.monitor_enabled = True
            store.save_monitor_state(latest_state)

    app = FastAPI(
        title="Kick Stream Monitor & Recorder",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if cfg.enable_api_docs else None,
        redoc_url="/redoc" if cfg.enable_api_docs else None,
        openapi_url="/openapi.json" if cfg.enable_api_docs else None,
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path == "/" or request.url.path.endswith((".html", ".js", ".css")):
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    app.state.settings = cfg
    app.state.store = store
    app.state.kick_client = kick
    app.state.process_runner = runner
    app.state.ia_uploader = ia_uploader
    app.state.coordinator = coordinator
    app.state.monitor = monitor
    app.state.queue_runner = queue_runner
    app.state.recordings = recordings
    app.state.auth = auth

    app.include_router(api_router)
    if STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
    return app


app = create_app()
