"""Bounded in-process job queue with leases.

The lease is what makes worker crashes survivable: a job that was dequeued
but never acknowledged becomes available again via `reap_expired`. A
`clock` callable is injected so tests can advance time without sleeping.
"""

import threading
import time
from collections import deque
from collections.abc import Callable

from voicemcp.domain.errors import QueueFullError


class InProcessJobQueue:
    def __init__(
        self,
        max_size: int = 64,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._max_size = max_size
        self._clock = clock or time.monotonic
        self._items: deque[tuple[str, float]] = deque()  # (job_id, available_at)
        self._leases: dict[str, float] = {}  # job_id -> lease expiry
        self._lock = threading.Lock()

    def enqueue(self, job_id: str) -> None:
        with self._lock:
            if len(self._items) + len(self._leases) >= self._max_size:
                raise QueueFullError(f"queue is full ({self._max_size} jobs)")
            self._items.append((job_id, self._clock()))

    def dequeue(self, lease_s: float, wait_s: float = 0.0) -> str | None:
        deadline = self._clock() + wait_s
        while True:
            with self._lock:
                now = self._clock()
                for i, (job_id, available_at) in enumerate(self._items):
                    if available_at <= now:
                        del self._items[i]
                        self._leases[job_id] = now + lease_s
                        return job_id
                if now >= deadline:
                    return None
            time.sleep(min(0.05, max(0.0, deadline - self._clock())))

    def requeue(self, job_id: str, delay_s: float = 0.0) -> None:
        with self._lock:
            self._leases.pop(job_id, None)
            self._items.append((job_id, self._clock() + delay_s))

    def ack(self, job_id: str) -> None:
        with self._lock:
            self._leases.pop(job_id, None)

    def reap_expired(self) -> list[str]:
        with self._lock:
            now = self._clock()
            expired = [
                job_id for job_id, lease_expiry in self._leases.items() if lease_expiry <= now
            ]
            for job_id in expired:
                del self._leases[job_id]
                self._items.append((job_id, now))
            return expired

    @property
    def depth(self) -> int:
        with self._lock:
            return len(self._items)
