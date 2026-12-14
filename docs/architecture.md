# Architecture

VoiceMCP is a ports-and-adapters system: the domain and services know
nothing about FastAPI, MCP, ffmpeg or any model. Dependency direction
points inward and is enforced by import-linter contracts (`.importlinter`).

```
  Browser (web page)          MCP client (Claude Desktop)
        |  HTTP/JSON                 |  stdio (MCP)
        v                            v
  +-------------+             +----------------+
  | FastAPI app |             | MCP server     |
  | (api/)      |             | (mcp_server/)  |
  +------+------+             +--------+-------+
         |      \                     |
         |       \------ httpx -------+
         |             (adapters/api_client)
         v
  +------------------+
  | bootstrap        |  composition root: builds concrete adapters
  +------------------+
         |
  +------+--------+      +---------------+
  | services      |      | worker (or    |
  | (use cases)   |      | inline loop)  |
  +------+--------+      +-------+-------+
         |                        |
  +------v------------------------v------+
  | ports (Protocols)                    |
  |  MediaProcessor  SampleValidator     |
  |  TTSEngine       AudioStore          |
  |  JobQueue        JobRepository       |
  +--------------------------------------+
         |
  +------v------------------------------------------+
  | adapters (swappable implementations)            |
  |  ffmpeg | fake       energy VAD | silero        |
  |  resemblyzer         chatterbox | fake          |
  |  local_fs            inprocess | redis         |
  |  sqlite | memory     token bucket               |
  +--------------------------------------------------+
         |
  +------v---------------------------------+
  | domain (pure python, no I/O)           |
  |  VoiceProfile, CloneJob, JobStatus     |
  |  state machine, errors, media sniffing |
  +-----------------------------------------+
```

## The moving parts

- **Domain** (`domain/`): entities, the job state machine (single source
  of truth for status transitions), stable error codes, magic-byte
  media sniffing. No imports from any other layer.
- **Ports** (`ports/`): Protocols the services depend on. Every heavy
  dependency hides behind one.
- **Services** (`services/`): use cases - CreateProfile, SubmitCloneJob
  (idempotency + backpressure), job runner (retries, lease-aware), job
  loop (reaping), TTL cleanup. All orchestration lives here, none in
  route handlers.
- **Adapters** (`adapters/`): concrete implementations. The `auto`
  validator picks Silero or the energy VAD depending on what is
  installed and logs its choice.
- **Entrypoints**: `api/` (FastAPI), `worker/` (compose worker), and
  `mcp_server/` (stdio MCP). All three build their wiring from
  `bootstrap.py`; the MCP server is an HTTP client of the API
  (ADR-0007).

## Request and job flow

1. `POST /v1/profiles` - stream-capped upload, sniffed by magic bytes,
   ffmpeg/fake extracts the first N seconds (mono 16 kHz WAV), the
   validator accepts or rejects with a code and a spoken message, the
   sample is stored under a generated key, the profile becomes active.
2. `POST /v1/clones` - text validated, idempotency key checked, rate
   limited, job created QUEUED and pushed to the bounded queue. Full
   queue -> 429 with Retry-After.
3. Worker: dequeues with a lease, flips to RUNNING, synthesizes
   (timeout-guarded), stores the clip atomically, SUCCEEDED. Failures
   retry with backoff, then FAILED. A crashed worker's lease expires;
   the reaper returns the job to the queue.
4. `GET /v1/jobs/{id}` - status, error code, audio URL. `GET
   /v1/audio/{id}` - download/stream.

## Observability

Structured JSON logs with request_id/job_id contextvars; `/healthz`,
`/readyz` (store round-trip + queue depth); Prometheus-style `/metrics`
with http counters, job counters by status, job duration, rejection
counters by error code.

## What is deliberately not here

Authentication, multi-tenancy, SSE progress, a second real engine,
watermarking - see the README "Later" list and the ADRs for the
trade-offs.
