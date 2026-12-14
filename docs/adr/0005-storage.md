# ADR 0005: Storage - sqlite + local disk, S3 behind the same ports

Date: 2026-12-14
Status: accepted

## Context

Jobs and profiles need durable metadata; audio needs content storage.
Single machine, single user, must run on a laptop.

## Decision

SQLite (WAL, one connection per thread, partial unique index on
idempotency keys) behind the repository ports; audio blobs on local disk
behind the `AudioStore` port with server-generated hex keys and atomic
saves. `repo=memory` implementations exist for tests and development.

## Alternatives considered

- Postgres: the writer already knows it, but it adds a service to run
  for zero user-facing benefit at this scale. The port makes it a later
  swap like the queue.
- S3-compatible object storage now: the same answer - `AudioStore.open`
  already defines the "materialize locally" seam an S3 adapter needs.

## Consequences

- Crash recovery actually works: a restarted worker finds RUNNING/QUEUED
  jobs in sqlite and the reaper reclaims stuck leases.
- Retention is a real delete: the TTL cleanup removes sample files and
  marks clips purged (audio_id=None), so old links stop resolving.
- Backups are a single directory (`VOICEMCP_DATA_DIR`).
