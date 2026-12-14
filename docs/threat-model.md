# Threat model (short and honest)

VoiceMCP is a single-user, self-hosted tool. That assumption drives
everything below; a multi-tenant hosted version needs a different model.

## Trust boundaries

- **Browser -> API**: local network. CORS is restricted via
  `VOICEMCP_CORS_ORIGINS` (empty by default = same-origin only).
- **MCP server -> API**: both run on the user's machine; the MCP server
  is as trusted as the user. It authenticates by being local.
- **Uploads -> ffmpeg**: the hostile input.

## Upload handling

- Size is capped while streaming (`VOICEMCP_MAX_UPLOAD_MB`), so an
  oversized body is cut off before it fills memory or disk.
- Content type is decided by magic bytes, never by file name or
  extension; anything unrecognizable is rejected (415).
- ffmpeg runs with a fixed argument list (no shell interpolation), a
  hard timeout, and `-loglevel error`. A decode failure surfaces as
  UNSUPPORTED_MEDIA, never as a crash.
- ffmpeg itself is a large C codebase parsing untrusted media - it runs
  in the same process space by design for an MVP. The next real
  mitigation would be a sandboxed transcode worker (separate container,
  no network), noted as future work.

## Path safety

- Storage keys are server-generated (`uuid4.hex.ext`); user-supplied
  paths never become storage keys. The local store validates the key
  shape and resolves within its root, so traversal attempts fail closed.
- The MCP `set_audio_sample(path)` tool reads files the user explicitly
  passes on their own machine - it has the user's privileges by design.
  The API itself never accepts a path, only bytes.

## Consent and misuse

- `consent=true` is enforced by the service, not the UI checkbox; the
  API refuses uploads without it (403).
- The single-speaker check reduces accidental multi-voice cloning. It is
  not identity verification and is documented as such.
- Samples and generated clips are deleted after `VOICEMCP_TTL_DAYS` by
  the cleanup loop; deleted files are gone from the store, and profiles
  whose sample expired are removed entirely.

## Abuse controls

- Token-bucket rate limit per client IP on submission endpoints
  (429 + Retry-After), and a bounded job queue (429 when full) so
  submission storms cannot exhaust the worker.

## Known gaps (deliberate, single-user MVP)

- No authentication: anyone who can reach the API can use it. Bind to
  localhost, or put it behind your own auth proxy before exposing it.
- No virus scanning of uploads.
- The MCP state file and clips directory inherit user permissions.
- No TLS; terminate it at a reverse proxy if the API must leave the
  machine.
