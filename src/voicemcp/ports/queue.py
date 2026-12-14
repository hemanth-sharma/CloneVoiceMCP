"""Job queue port. In-process implementation now, Redis swap later."""

from typing import Protocol

from voicemcp.domain.errors import QueueFullError


class JobQueue(Protocol):
    def enqueue(self, job_id: str) -> None:
        """Add a job; raises QueueFullError when the bounded queue is full."""
        ...

    def dequeue(self, lease_s: float, wait_s: float = 0.0) -> str | None:
        """Take the next available job and hold a lease on it.

        The lease must be released with `ack` on success or `requeue` on
        failure; jobs whose lease expires are returned by `reap_expired`.
        Blocks up to `wait_s` when the queue is empty.
        """
        ...

    def requeue(self, job_id: str, delay_s: float = 0.0) -> None: ...

    def ack(self, job_id: str) -> None: ...

    def reap_expired(self) -> list[str]:
        """Return job ids whose lease ran out and make them available again."""
        ...

    @property
    def depth(self) -> int: ...


__all__ = ["JobQueue", "QueueFullError"]
