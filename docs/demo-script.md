# 60-second demo script

Goal: a stranger understands the project in one minute. Record at a
normal pace; the numbers come from docs/benchmarks.md.

1. **(0:00-0:10) The problem.** "VoiceMCP clones a voice from a short
   sample and speaks any text in it - usable from a browser or directly
   from Claude Desktop over MCP."
2. **(0:10-0:25) Web flow.** Show the page. Record a sample (live bars,
   countdown). Upload; the sample validates and activates. Paste a
   sentence, generate, play the clip.
3. **(0:25-0:40) Rejection path.** Upload a silent clip. The API answers
   `NO_SPEECH` and the page *speaks* the explanation. Mention consent is
   enforced by the API, not the checkbox.
4. **(0:40-0:50) MCP.** Switch to Claude Desktop: "set my sample to
   recording.m4a" -> "read this summary aloud in my voice" -> audio
   plays. Point out the same REST API served both flows.
5. **(0:50-1:00) Engineering close.** "Async jobs with idempotency,
   lease-based crash recovery, bounded queue with 429 backpressure,
   ports and adapters throughout, 90+ tests, every number in the
   benchmark doc is measured, not estimated."

Recording notes: `asciinema` or a normal screen recorder; keep the
terminal logs (JSON with request ids) visible for a few seconds at the
end.
