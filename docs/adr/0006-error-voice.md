# ADR 0006: Error voice - browser speechSynthesis, with the API
contract carrying the text

Date: 2026-12-14
Status: accepted

## Context

Rejections should explain themselves out loud ("I could not hear any
speech in that recording..."), per the product spec. Who speaks?

## Decision

The API returns a `spoken_message` field inside the error envelope for
validation failures and other user-facing errors; the web page feeds
that text to the browser's built-in `speechSynthesis` (toggleable in the
UI, on by default). The text message is always shown as well.

## Alternatives considered

- Server-side pre-rendered clip with a generic voice: needs another
  model or TTS dependency, extra storage, and requests would get heavier
  precisely when they are failing.
- Rendering in the cloned voice: actively wrong - speaking in the very
  voice being cloned about its own failed validation is confusing and a
  little creepy.

## Consequences

- Zero server cost and it works offline in the browser.
- Voice quality varies per browser/OS; acceptable for an explanation.
- The MCP path never speaks - it returns actionable text to the model
  instead, which suits its text-only channel.
