# ADR 0008: Validation stack - composite checks, best available VAD

Date: 2026-12-14
Status: accepted

## Context

Samples must contain speech and (ideally) a single speaker. Torch-based
checkers (Silero, Resemblyzer) are good at this but drag in heavy
dependencies the core must not require.

## Decision

Validation is a composite of small single-purpose checks run in order:
duration (free) -> speech presence -> speaker check. Each returns a
result with reason, code and metrics, and the composite short-circuits
on the first rejection.

The `auto` validator picks the best available implementation per check:
Silero when torch is installed, an energy-based VAD otherwise;
Resemblyzer when importable, no speaker check otherwise - and it logs
which path is active, including a warning that multi-speaker samples
will pass when the speaker check is absent. Thresholds live in config
and are tuned on the labeled clip set.

## Alternatives considered

- Making torch a hard dependency: rejects the project's core promise
  (the whole flow runs with fakes in seconds).
- One big validator class doing all checks: harder to test, harder to
  explain, and the metrics would be a black box.

## Consequences

- Honest degradation: the energy VAD cannot reliably tell hum or noise
  from speech, and the benchmark shows it (one noise false positive out
  of four clips) instead of hiding it.
- New checks (e.g. language detection) are one class + one line in the
  composite.
