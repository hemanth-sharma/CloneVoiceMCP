"""Job status state machine.

The transition table is the single source of truth; worker and services must
go through `transition()` so an illegal move fails loudly instead of
corrupting a job in the repository.
"""

from voicemcp.domain.errors import IllegalTransitionError
from voicemcp.domain.models import CloneJob, JobStatus

# RUNNING -> QUEUED happens when a lease expires (worker died mid-job).
# RETRYING -> QUEUED happens when the worker schedules the next attempt.
TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.QUEUED: {JobStatus.RUNNING},
    JobStatus.RUNNING: {
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.RETRYING,
        JobStatus.QUEUED,
    },
    JobStatus.RETRYING: {JobStatus.QUEUED, JobStatus.RUNNING},
    JobStatus.SUCCEEDED: set(),
    JobStatus.FAILED: set(),
}

TERMINAL_STATUSES = frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED})


def can_transition(src: JobStatus, dst: JobStatus) -> bool:
    return dst in TRANSITIONS[src]


def transition(job: CloneJob, dst: JobStatus) -> None:
    """Move `job` to `dst` or raise IllegalTransitionError."""
    if not can_transition(job.status, dst):
        raise IllegalTransitionError(
            f"job {job.id} cannot go from {job.status.value} to {dst.value}"
        )
    job.status = dst
