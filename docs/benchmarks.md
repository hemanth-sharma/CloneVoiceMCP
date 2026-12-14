# Benchmarks

Everything here was measured with the scripts in `benchmarks/`. Numbers
are only stated for configurations that were actually run in this
environment; the model-dependent rows are deliberately left as "pending"
until the heavy extras are installed on real hardware - no invented
values.

Environment for the numbers below: Debian 13 container, 2 vCPU of an
Intel Xeon host, 4 GB RAM, Python 3.12, ffmpeg 7.1, no GPU. Fake TTS
engine, energy VAD (no torch installed), sqlite repo, in-process queue.

Date: 2026-12-14

## Real-time factor (`benchmarks/rtf.py --engine fake`)

Baseline for the harness itself; the fake engine's cost is WAV
synthesis in Python, not a model. Re-run with `--engine chatterbox`
once the `[tts]` extra is installed.

| case | audio | generation | RTF |
|---|---|---|---|
| short (40 chars) | 3.64 s | 0.059 s | 0.016 |
| medium (220 chars) | 17.36 s | 0.261 s | 0.015 |
| long (900 chars) | 30.00 s (capped) | 0.456 s | 0.015 |

Chatterbox on this CPU: **pending** (needs `pip install '.[tts]'`).

## Validation accuracy (`benchmarks/validation_accuracy.py`)

Labeled set: 4 synthetic clips (espeak speech, two overlapping espeak
voices, digital silence, pink noise). Small on purpose - it grows with
real recordings; the script prints the same confusion matrix either way.

Speech-presence level (energy VAD baseline):

| metric | value |
|---|---|
| true positives (speech accepted) | 2 |
| false negatives (speech rejected) | 0 |
| true negatives (silence rejected) | 1 |
| false positives (noise accepted) | 1 |
| accuracy | 0.75 of 4 |

The noise false positive is the documented energy-VAD weakness.
Silero (`[vad]` extra): **pending**.
Speaker-level accuracy with resemblyzer (`[speaker]` extra): **pending**.

## Concurrency behavior (`benchmarks/concurrency.py --n 12`)

API with `queue_size=8`, inline worker, fake engine - i.e. the
backpressure story, not the inference speed story.

| metric | value |
|---|---|
| burst of 12 submissions | 8 accepted (202), 4 rejected (429 + Retry-After) |
| burst submit wall time | 0.04 s |
| queue depth after burst | 7 |
| time-to-complete p50 | 0.03 s |
| time-to-complete p95 | 0.16 s |
| jobs failed | 0 |

Takeaway: the system shed load cleanly at the configured queue bound
instead of falling over - that is the behavior the API tests also
assert on.

## Model-dependent metrics (scripts ready, numbers pending)

| metric | script | status |
|---|---|---|
| voice similarity (Resemblyzer cosine, sample vs output, plus different-speaker baseline) | `benchmarks/similarity.py` | pending `[speaker]` extra |
| intelligibility (Whisper WER on output vs input) | `benchmarks/wer.py` | pending `[speaker]` + faster-whisper |
| tool latency (MCP clone request -> playable file, p50/p95) | time `clone` tool with a real engine | pending `[tts]` extra |

The placeholders are the honest part: they name exactly what has to be
installed and run before the numbers exist.
