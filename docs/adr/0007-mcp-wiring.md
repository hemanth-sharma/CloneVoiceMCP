# ADR 0007: MCP server talks to the REST API, not to the services

Date: 2026-12-14
Status: accepted

## Context

The MCP tools (`set_audio_sample`, `clone`, `play`) need the same
behavior as the web app. Two wiring options: import the application
services directly (in-process), or have the MCP server call the HTTP API
like any other client.

## Decision

The MCP server is a thin client of the REST API over HTTP (`httpx`
adapter in `adapters/api_client.py`). Tool handlers parse arguments,
call the API, and format short results; they contain no business logic.

## Alternatives considered

- Importing services directly: fewer moving parts, but the MCP server
  would need the same composition root in a second process, and it could
  no longer point at a remote VoiceMCP instance later.
- Reimplementing the logic in the MCP server: obvious duplication,
  rejected.

## Consequences

- One behavior to test and defend: uploads, validation, idempotency and
  job polling are identical for web and MCP clients.
- The MCP server needs a running API; `make run` or docker-compose
  provides one. The setup page documents this prerequisite.
- `clone` uses a deterministic idempotency key (uuid5 of the text), so a
  model retrying the same request dedupes server-side instead of
  generating twice. Different profile + same text would still replay -
  acceptable for a single-user MVP, noted as a limitation.
- Playback and file paths work because the MCP server runs locally over
  stdio; a remote MCP deployment could not play audio on the user's
  machine, which the setup page states explicitly.
