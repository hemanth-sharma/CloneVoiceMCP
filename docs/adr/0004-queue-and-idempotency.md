# ADR 0004: Queue and idempotency - in-process first, Redis for scale

Date: 2026-12-14
Status: accepted

## Context

Jobs must be queueable, retryable and never generated twice for one
client intent. Redis is "optional but recommended" for a single-machine
MVP; the question is what to build first.

## Decision

Start with a bounded in-process queue (leases, delayed requeue, expired-
lease reaping) behind the `JobQueue` port, and a Redis implementation of
the same port for the multi-process setup. Idempotency lives in the job
repository: unique index on `idempotency_key`, same key + same text is a
replay (200), same key + different text is 409, no key allowed.

Delivery is at-least-once; the worker is idempotent (a job in any state
but QUEUED is skipped) and writes results atomically (temp file +
rename). Failures retry with exponential backoff, dead-letter to FAILED
after max attempts. A lease/visibility timeout requeues jobs whose
worker died.

## Alternatives considered

- Redis (or RabbitMQ) from day one: operationally heavier for an MVP,
  and the port abstraction exists precisely to make this swap cheap -
  it was done in one commit.
- Exactly-once delivery: not worth the distributed bookkeeping for this
  use case; dedupe at the worker is sufficient.

## Consequences

- With the in-process queue, a *separate* worker process cannot see the
  API's jobs - the app logs a loud warning about this at startup, and
  docker-compose always runs redis.
- Queue depth is bounded; overflow is honest 429 backpressure with
  Retry-After, verified by the concurrency benchmark.
