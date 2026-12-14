# ADR 0003: Asynchronous jobs instead of blocking requests

Date: 2026-12-14
Status: accepted

## Context

Cloning takes seconds to minutes with a real model. A synchronous HTTP
request would hold connections open, need long timeouts, and make
retries and crashes messy.

## Decision

`POST /v1/clones` returns 202 with a job id and a `Location` header;
clients poll `GET /v1/jobs/{id}`. The job moves through the domain state
machine (QUEUED -> RUNNING -> SUCCEEDED | FAILED, with RETRYING for
scheduled attempts). A separate worker process consumes the queue; for
convenience the API can run the same loop as an inline thread
(`VOICEMCP_INLINE_WORKER=true`), which is the development default.

## Alternatives considered

- Synchronous request with a long timeout: simplest, but bad UX, no
  natural retry point, and the connection dies mid-generation on
  proxies.
- SSE for progress: nicer polling story, deliberately parked in the
  "Later" list - polling is enough for an MVP and SSE is an incremental
  change to `GET /v1/jobs/{id}`.

## Consequences

- Idempotency, retries and lease recovery apply uniformly (ADR-0004).
- The worker can run on different hardware (e.g. a GPU box) with only a
  shared queue and storage.
- Cost: clients must poll. The web page and MCP tool both encapsulate
  that today.
