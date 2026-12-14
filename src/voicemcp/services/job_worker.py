"""Worker loop: reap expired leases, then drain the queue.

Runs in the compose worker process (`python -m voicemcp.worker`) or as a
background thread inside the API when inline_worker is on. Reaping is
what makes a crashed worker survivable: a job whose lease expired and
whose row is still RUNNING gets put back in the queue.
"""

import logging
from threading import Event

from voicemcp.domain.models import JobStatus
from voicemcp.domain.state import transition
from voicemcp.logging import job_id_var
from voicemcp.ports.queue import JobQueue
from voicemcp.ports.repo import JobRepository
from voicemcp.services.job_runner import JobRunner

logger = logging.getLogger(__name__)


def run_worker_loop(
    runner: JobRunner,
    queue: JobQueue,
    jobs: JobRepository,
    stop_event: Event,
    *,
    lease_s: float,
    poll_s: float,
) -> None:
    while not stop_event.is_set():
        # 1. recover jobs whose worker died mid-run
        for recovered_id in queue.reap_expired():
            job = jobs.get(recovered_id)
            if job is not None and job.status is JobStatus.RUNNING:
                transition(job, JobStatus.QUEUED)
                jobs.save(job)
                logger.info("recovered job from expired lease", extra={"job_id": recovered_id})

        # 2. do one job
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


# dev alias; the inline worker and the compose worker run the same loop
run_inline = run_worker_loop
