# VoiceMCP

Clone a voice from a short audio sample and generate speech from text - as a web app,
a REST API, and an MCP server that AI clients like Claude Desktop can call
(`set_audio_sample`, `clone`, `play`).

Status: work in progress, built in vertical slices. See `docs/adr/` for the
decisions behind the design.

## Why this exists

A portfolio project to demonstrate backend system design, clean code, testing and
practical AI engineering: async job pipeline, idempotency, retries, backpressure,
ports-and-adapters architecture, a real MCP server.

## Quickstart

```bash
make setup          # venv + editable install with dev tools
make test           # fast test suite (no models, no network needed)
make lint type      # ruff + import contracts + mypy
```

The system runs end to end with a fake TTS engine and an energy-based VAD before
any model is installed, on purpose - that keeps development shippable while the
heavy dependencies (torch, Chatterbox TTS) stay optional extras.

More docs: `docs/architecture.md`, `docs/adr/`, `docs/benchmarks.md`.

## Responsible use

Voice cloning needs consent. The API rejects samples without an explicit consent
flag, and the single-speaker check is a safeguard against accidents - not proof of
identity. Samples and generated audio are deleted after a configurable TTL.
