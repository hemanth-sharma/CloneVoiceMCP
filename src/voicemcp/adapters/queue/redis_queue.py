"""Redis-backed job queue with leases and delayed requeue.

Same contract as InProcessJobQueue; the swap itself is the demonstration
of the port abstraction (see ADR-0004). Bookkeeping:

  <ns>:available  zset  job_id -> epoch-ms when it may be dequeued
  <ns>:leases     zset  job_id -> epoch-ms when its lease expires

Dequeue is a tiny Lua script so move + lease are atomic.
"""

import time
from typing import Any

from voicemcp.domain.errors import QueueFullError

_DEQUEUE_LUA = """
local ids = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1], 'LIMIT', 0, 1)
if #ids == 0 then return nil end
redis.call('ZREM', KEYS[1], ids[1])
redis.call('ZADD', KEYS[2], ARGV[2], ids[1])
return ids[1]
"""


class RedisJobQueue:
    def __init__(
        self,
        url: str,
        *,
        max_size: int = 64,
        namespace: str = "voicemcp",
    ) -> None:
        try:
            import redis
        except ImportError as exc:
            raise ImportError("RedisJobQueue needs redis: pip install redis") from exc
        self._r = redis.Redis.from_url(url, decode_responses=True)
        self._max_size = max_size
        self._available = f"{namespace}:available"
        self._leases = f"{namespace}:leases"
        self._dequeue = self._r.register_script(_DEQUEUE_LUA)

    def _now_ms(self) -> int:
        return int(time.time() * 1000)

    def enqueue(self, job_id: str) -> None:
        pending = self._r.zcard(self._available) + self._r.zcard(self._leases)
        if pending >= self._max_size:
            raise QueueFullError(f"queue is full ({self._max_size} jobs)")
        self._r.zadd(self._available, {job_id: self._now_ms()})

    def dequeue(self, lease_s: float, wait_s: float = 0.0) -> str | None:
        deadline = time.monotonic() + wait_s
        while True:
            now = self._now_ms()
            lease_expiry = now + int(lease_s * 1000)
            job_id: Any = self._dequeue(
                keys=[self._available, self._leases],
                args=[now, lease_expiry],
                client=self._r,
            )
            if job_id is not None:
                return str(job_id)
            if time.monotonic() >= deadline:
                return None
            time.sleep(min(0.05, max(0.01, deadline - time.monotonic())))

    def requeue(self, job_id: str, delay_s: float = 0.0) -> None:
        self._r.zrem(self._leases, job_id)
        self._r.zadd(self._available, {job_id: self._now_ms() + int(delay_s * 1000)})

    def ack(self, job_id: str) -> None:
        self._r.zrem(self._leases, job_id)

    def reap_expired(self) -> list[str]:
        now = self._now_ms()
        expired = self._r.zrangebyscore(self._leases, "-inf", now)
        for job_id in expired:
            self._r.zrem(self._leases, job_id)
            self._r.zadd(self._available, {job_id: now})
        return list(expired)

    @property
    def depth(self) -> int:
        return int(self._r.zcard(self._available))

    def close(self) -> None:
        self._r.close()
