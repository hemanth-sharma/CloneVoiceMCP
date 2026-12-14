"""Dev/default worker loop running inside the API process.

The compose setup runs `python -m voicemcp.worker` instead, which gives the
same behavior in an isolated process (a slow or crashing model can't take
the API down). This loop exists so `make run` alone is fully functional.
"""

import logging
from threading import Event

from voicemcp.logging import job_id_var
from voicemcp.ports.queue import JobQueue
from voicemcp.worker.runner import JobRunner

logger = logging.getLogger(__name__)


def run_inline(
    runner: JobRunner,
    queue: JobQueue,
    stop_event: Event,
    *,
    lease_s: float,
    poll_s: float,
) -> None:
    while not stop_event.is_set():
        job_id = queue.dequeue(lease_s=lease_s, wait_s=poll_s)
        if job_id is None:
            continue
        token = job_id_var.set(job_id)
        try:
            runner.process_one(job_id)
            queue.ack(job_id)
        except Exception:
            logger.exception("job processing crashed")
            queue.requeue(job_id)
        finally:
            job_id_var.reset(token)
