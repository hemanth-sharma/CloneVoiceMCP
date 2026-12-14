# ADR 0001: Ports and adapters (hexagonal) architecture

Date: 2026-12-14
Status: accepted

## Context

VoiceMCP has three frontends (web UI, REST API, MCP server) and several
replaceable technology choices (TTS engine, VAD/speaker checks, storage,
queue). Interviewers will ask how the design handles swapping any of these,
and how the core stays testable without torch, ffmpeg or a network.

## Decision

Layered hexagonal architecture. The `domain` package holds entities, the job
state machine and error types, and imports nothing. `services` implement use
cases against `ports` (Protocols in `voicemcp.ports`). Everything with I/O or
a model dependency lives in `adapters` and depends inward only. The FastAPI
app, MCP server and worker are entry points; they wire concrete adapters in
one composition root (`api/deps.py` for the API, the worker entrypoint for
the worker) and pass dependencies explicitly - no module-level singletons.

Dependency direction is enforced with import-linter contracts, not just
convention.

## Alternatives considered

- Plain layered MVC (routes call models directly): fastest to start, but the
  TTS engine and queue would be welded into request handlers, and the MCP
  server would need duplicated logic or a refactor later.
- Microservices from day one: the MVP is one machine and one user; separate
  deployables would add operational cost with no payoff. The only real
  process split is API vs inference worker, handled with docker-compose.

## Consequences

- Every heavy dependency (torch, ffmpeg, redis) hides behind a Protocol, so
  the whole test suite runs in seconds with fakes.
- Adding an engine or storage backend touches one adapter plus config - no
  edits to services or domain (open/closed in practice).
- Cost: more files and an explicit wiring step. For a project this size it
  earns its place because each port already has at least two implementations
  (real + fake) or a planned swap (in-process queue -> redis).
