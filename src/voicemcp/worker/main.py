"""Worker process entrypoint: same composition root, separate process.

A slow or crashing model must not take the API down - that is the whole
point of this process (see ADR-0002/0003).
"""

import signal
import threading

from voicemcp.bootstrap import build_container
from voicemcp.config import Settings
from voicemcp.logging import get_logger, setup_logging
from voicemcp.worker.loop import run_worker_loop

logger = get_logger("voicemcp.worker")


def main() -> None:
    settings = Settings()
    setup_logging(settings.log_level)
    container = build_container(settings)

    stop = threading.Event()

    def _stop(signum, frame) -> None:  # type: ignore[no-untyped-def]
        logger.info("worker stopping", extra={"signal": signum})
        stop.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    logger.info(
        "worker started",
        extra={
            "engine": settings.engine,
            "queue": "redis" if settings.redis_url else "inprocess",
        },
    )
    run_worker_loop(
        container.runner,
        container.queue,
        container.jobs,
        stop,
        lease_s=settings.lease_seconds,
        poll_s=settings.worker_poll_seconds,
    )


if __name__ == "__main__":
    main()
