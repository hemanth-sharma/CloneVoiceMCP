# VoiceMCP

Clone a voice from a short audio sample and speak any text in it - from a
web page, a REST API, or Claude Desktop through MCP
(`set_audio_sample`, `clone`, `play`).

Built for my own local setup, structured like a production service: a ports-and-adapters core that decouples the API and MCP server from heavy ML models, backed by an async job pipeline (idempotency, lease-based crash recovery, bounded-queue backpressure) and reproducible benchmarks.

<!-- demo GIF / screenshots -->

## Quickstart

The core runs with a fake TTS engine and an energy VAD - no torch, no
models, no network - which is deliberate: the system is shippable while
the heavy extras stay optional.

```bash
make setup     # venv + editable install with dev tools
make run       # uvicorn on 127.0.0.1:8000, web UI at /
make test      # fast suite (no models, no network)
make lint type # ruff + import contracts + mypy strict

```

With real adapters (ffmpeg present):

```bash
VOICEMCP_MEDIA_PROCESSOR=ffmpeg VOICEMCP_VALIDATOR=auto make run
```
With real voice cloning on CPU (pocket-tts, ~225 MB weights — requires accepting terms for kyutai/pocket-tts on Hugging Face and logging in with a Read token via uv run hf auth login):
With a real model (CPU works, GPU is faster - needs `pip install '.[tts]'`):

```bash
uv sync --extra pocket
VOICEMCP_MEDIA_PROCESSOR=ffmpeg VOICEMCP_VALIDATOR=auto \
VOICEMCP_ENGINE=pocket make run
```
With Chatterbox (best on GPU — heavy ~3.2 GB weights, needs uv sync --extra tts):
```bash
VOICEMCP_MEDIA_PROCESSOR=ffmpeg VOICEMCP_VALIDATOR=auto \
VOICEMCP_ENGINE=chatterbox make run
```

One-command container start (separate worker + redis):

```bash
docker compose up --build
```

## How it works

- **Upload a sample** (record in-browser or file). The first 20 s are
  extracted to mono 16 kHz WAV, validated (speech present, one speaker)
  and activated as the profile. Rejections carry a machine code plus a
  `spoken_message` the page reads aloud.
- **Submit text**. `POST /v1/clones` returns 202 with a job id;
  generation never blocks the request. `Idempotency-Key` makes retries
  safe: same key + same text replays, same key + different text is 409.
- **A worker** runs synthesis with retries/backoff, a visibility timeout
  (a crashed worker's jobs are recovered), and atomic result writes.
- **Poll and play**: `GET /v1/jobs/{id}` -> `GET /v1/audio/{id}`.

See `docs/architecture.md` for the diagram, `docs/adr/` for the
decisions (engine, async jobs, queue/idempotency, storage, error voice,
validation stack, MCP wiring), and `docs/threat-model.md` for the
security posture.

## API (v1)

| method | path | purpose |
|---|---|---|
| POST | `/v1/profiles` | multipart upload + consent, create/activate profile |
| GET | `/v1/profiles/active` | current profile (404 if none) |
| POST | `/v1/clones` | submit text, 202 + job id (Idempotency-Key header) |
| GET | `/v1/jobs/{id}` | status, error code, audio URL |
| GET | `/v1/audio/{id}` | download/stream (`?download=true` for attachment) |
| GET | `/healthz` `/readyz` `/metrics` | ops |

OpenAPI docs live at `/docs`. All errors share one envelope:
`{"error": {"code", "message", "request_id", "spoken_message?"}}`.

## MCP setup

The MCP server runs locally over stdio and calls the same REST API
(`make run` first). Add to Claude Desktop's config:

```json
{
  "mcpServers": {
    "voicemcp": {
      "command": ".venv/bin/python",
      "args": ["-m", "voicemcp.mcp_server"]
    }
  }
}
```
(On Windows, use ".venv\\Scripts\\python.exe" for command.)

Then: "set my sample to recording.m4a", "read this summary aloud in my
voice", "play it". Playback works because everything runs on your
machine; a remote MCP deployment could not play local audio.

## Testing

```bash
make test       # fast: state machine, services, API with fakes, mcp tools
pytest -m slow  # ffmpeg/espeak integration, validation pipeline
```

Fakes over mocks: services are tested against in-memory repos, a fake
engine that emits real WAV bytes, and controllable clocks. CI runs ruff,
import-linter (dependency direction), mypy and the fast suite.

## Benchmarks

Measured, not estimated - see `docs/benchmarks.md`. Highlights from this
environment (2 vCPU container, fake engine, energy VAD):

- 12-submission burst against a queue of 8: 8 accepted, 4 rejected with
  429 + Retry-After, zero failures - backpressure behaves.
- Validation accuracy 0.75 on the synthetic labeled set; the noise false
  positive is the documented energy-VAD weakness (Silero closes it).
- RTF harness ready; model numbers pending real hardware - stated as
  pending rather than invented.

## Responsible use

Consent is enforced by the API (`consent=true` required, 403 otherwise),
not just a UI checkbox. The single-speaker check guards against
accidents - it is not identity verification. Samples and generated
clips are deleted after `VOICEMCP_TTL_DAYS` (default 7). The threat
model and its gaps are written down in `docs/threat-model.md`.

## Later (deliberately out of scope)

- Server-sent events for job progress (polling suffices for MVP)
- Watermarking / spoken-disclosure prefix on generated audio
- Public demo deployment with auth and quotas
- Postgres / S3 adapters behind the existing ports

## Repo layout

```
src/voicemcp/
  domain/       entities, state machine, errors (no I/O)
  ports/        Protocols: media, validation, tts, storage, queue, repo
  services/     use cases: profile, clone, job runner, worker loop, cleanup
  adapters/     ffmpeg, energy VAD / silero / resemblyzer, pocket_tts, chatterbox,
                local fs, sqlite / memory repos, queues, rate limiter
  api/          FastAPI app, routes, schemas, error envelope, metrics
  mcp_server/   stdio MCP server (thin tools over the REST API)
  worker/       worker process entrypoint
  web/          single-page frontend (vanilla JS modules)
tests/          unit / integration / mcp, fixtures generator
benchmarks/     rtf, validation accuracy, concurrency, similarity, wer
docs/           architecture, ADRs, benchmarks, threat model, demo script
```
