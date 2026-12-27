"""FastAPI application factory."""

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import voicemcp
from voicemcp.api.deps import Container
from voicemcp.api.errors import install_error_handlers
from voicemcp.api.middleware import RequestIdMiddleware
from voicemcp.api.routes import audio, clones, health, profiles
from voicemcp.bootstrap import build_container
from voicemcp.config import Settings
from voicemcp.logging import get_logger
from voicemcp.services.job_worker import run_worker_loop

logger = get_logger("voicemcp.app")

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def create_app(container: Container | None = None, settings: Settings | None = None) -> FastAPI:
    container = container or build_container(settings)
    s = container.settings

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if not s.inline_worker and not s.redis_url:
            # the in-process queue lives inside this process; a separate
            # worker would never see its jobs
            logger.warning(
                "inline_worker=false without redis_url: no process will "
                "pick up jobs. Set VOICEMCP_REDIS_URL or enable the "
                "inline worker."
            )

        cleanup_thread: threading.Thread | None = None
        if s.ttl_days > 0:

            def cleanup_loop() -> None:
                while not container.stop_event.is_set():
                    try:
                        container.cleanup.run_once()
                    except Exception:
                        logger.exception("cleanup failed")
                    container.stop_event.wait(s.cleanup_interval_seconds)

            container.stop_event.clear()
            cleanup_thread = threading.Thread(target=cleanup_loop, name="ttl-cleanup", daemon=True)
            cleanup_thread.start()
            logger.info("ttl cleanup started")

        if s.inline_worker:
            container.stop_event.clear()
            thread = threading.Thread(
                target=run_worker_loop,
                args=(
                    container.runner,
                    container.queue,
                    container.jobs,
                    container.stop_event,
                ),
                kwargs={"lease_s": s.lease_seconds, "poll_s": s.worker_poll_seconds},
                name="inline-worker",
                daemon=True,
            )
            container.worker_thread = thread
            thread.start()
            logger.info("inline worker started")
        try:
            yield
        finally:
            container.stop_event.set()
            if container.worker_thread is not None:
                container.worker_thread.join(timeout=5)
            if cleanup_thread is not None:
                cleanup_thread.join(timeout=5)

    app = FastAPI(
        title="VoiceMCP",
        version=voicemcp.__version__,
        description="Voice cloning with a REST API and an MCP server.",
        lifespan=lifespan,
    )
    app.state.container = container
    install_error_handlers(app, s, container.metrics)
    app.add_middleware(RequestIdMiddleware, metrics=container.metrics)
    if s.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=s.cors_origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "Idempotency-Key", "X-Request-Id"],
            expose_headers=["X-Request-Id"],
        )

    app.include_router(profiles.router)
    app.include_router(clones.router)
    app.include_router(audio.router)
    app.include_router(health.router)

    if (WEB_DIR / "index.html").is_file():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

    return app


# app = create_app()
