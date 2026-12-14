# ADR 0002: TTS engine choice (Chatterbox, behind a port)

Date: 2026-12-14
Status: accepted

## Context

The MVP needs one real voice-cloning engine. Requirements beyond audio
quality: permissive license, CPU inference (no GPU assumed), voice
conversion from a short reference sample, and reasonable speed.

## Decision

Chatterbox (Resemble AI) is the first real engine, implemented behind
the `TTSEngine` Protocol. Checked license: MIT at the time of writing -
re-verify before any public demo, since model licenses move.

The engine is an optional extra (`pip install '.[tts]'`), imported
lazily, model loaded on first synthesis. The fake engine remains the
default configuration so the whole system runs and tests pass without
torch.

## Alternatives considered

- OpenVoice: capable but a more complicated dependency chain; noted as a
  second engine for comparison if time allows (the port makes it a
  drop-in).
- Coqui XTTS: license moved away from permissive use - avoided.
- Cloud APIs (ElevenLabs etc.): violates the self-contained portfolio
  goal and adds cost and a key-management story.

## Consequences

- Swapping or benchmarking engines is a config change, not a refactor.
- First synthesis pays model-load cost (seconds); the worker keeps it
  loaded in memory afterwards.
- ADR 0009-style comparison is planned once both engines run on the
  same hardware: similarity, RTF, WER.
