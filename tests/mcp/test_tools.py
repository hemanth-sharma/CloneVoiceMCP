"""MCP tool behavior with a stubbed API client - no HTTP, no protocol."""

import json
from pathlib import Path

from voicemcp.adapters.api_client import ApiError
from voicemcp.mcp_server.playback import PlaybackError
from voicemcp.mcp_server.server import build_mcp
from voicemcp.mcp_server.tools import build_tools, idempotency_key_for


class StubClient:
    """Same surface as VoicemcpApiClient; canned responses."""

    def __init__(self, *, fail_after: int | None = None) -> None:
        self.jobs: dict[str, dict] = {}
        self.downloads: list[str] = []
        self.submits: list[tuple[str, str]] = []
        self.upload_error: ApiError | None = None
        self.fail_after = fail_after
        self.polls = 0

    def upload_profile(self, file_path: Path) -> dict:
        if self.upload_error:
            raise self.upload_error
        return {
            "id": "prof-1",
            "sample_duration_s": 3.0,
            "consent_confirmed": True,
            "active": True,
            "created_at": "2026-01-01T00:00:00Z",
        }

    def submit_clone(self, text: str, idempotency_key: str) -> dict:
        self.submits.append((text, idempotency_key))
        job_id = f"job-{len(self.submits)}"
        self.jobs[job_id] = {"id": job_id, "status": "queued"}
        return {
            "job_id": job_id,
            "status": "queued",
            "replayed": False,
            "idempotency_key": idempotency_key,
            "poll_url": f"/v1/jobs/{job_id}",
        }

    def get_job(self, job_id: str) -> dict:
        self.polls += 1
        job = self.jobs[job_id]
        if self.fail_after is None or self.polls <= self.fail_after:
            return job
        job["status"] = "succeeded"
        job["audio_url"] = "/v1/audio/abc123.wav"
        return job

    def download_audio(self, audio_url: str, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        self.downloads.append(audio_url)
        dest = dest_dir / Path(audio_url).name
        dest.write_bytes(b"RIFF-fake-clip")
        return dest


def test_idempotency_key_is_stable_per_text() -> None:
    assert idempotency_key_for("same text") == idempotency_key_for("same text")
    assert idempotency_key_for("same text") != idempotency_key_for("other text")


def test_set_audio_sample_missing_file(tmp_path) -> None:
    tools = build_tools(StubClient(), tmp_path / "state.json")
    message = tools.set_audio_sample("/nope/missing.wav")
    assert "File not found" in message


def test_set_audio_sample_success(tmp_path) -> None:
    clip = tmp_path / "me.wav"
    clip.write_bytes(b"RIFF")
    tools = build_tools(StubClient(), tmp_path / "state.json")
    message = tools.set_audio_sample(str(clip))
    assert "profile prof-1" in message
    assert "clone(text)" in message


def test_set_audio_sample_api_error_is_actionable(tmp_path) -> None:
    client = StubClient()
    client.upload_error = ApiError("NO_SPEECH", "speech ratio 0.00", 422)
    clip = tmp_path / "me.wav"
    clip.write_bytes(b"RIFF")
    tools = build_tools(client, tmp_path / "state.json")
    message = tools.set_audio_sample(str(clip))
    assert message.startswith("Error NO_SPEECH")


def test_clone_success_returns_path_and_tracks_last(tmp_path) -> None:
    client = StubClient(fail_after=0)  # job succeeds on first poll
    state = tmp_path / "state.json"
    tools = build_tools(client, state, poll_interval_s=0.01)

    message = tools.clone("read this aloud")

    assert "Generated audio ready" in message
    assert str(tmp_path) in message
    saved = json.loads(state.read_text())
    assert saved["last_audio_id"] == "abc123.wav"
    assert client.submits[0][1] == idempotency_key_for("read this aloud")


def test_clone_timeout_returns_job_id(tmp_path) -> None:
    client = StubClient()  # never finishes
    tools = build_tools(
        client,
        tmp_path / "state.json",
        poll_timeout_s=0.2,
        poll_interval_s=0.01,
    )
    message = tools.clone("very long text")
    assert "Still generating" in message
    assert "job-1" in message
    # no state written on timeout
    assert not (tmp_path / "state.json").exists()


def test_clone_failure_reports_code(tmp_path) -> None:
    client = StubClient()
    state = tmp_path / "state.json"
    tools = build_tools(client, state, poll_interval_s=0.01)
    # pre-mark the job failed before the first poll
    original_get = client.get_job

    def fail_immediately(job_id: str) -> dict:
        client.jobs[job_id].update(
            {
                "status": "failed",
                "error": {"code": "NO_ACTIVE_PROFILE", "message": "gone"},
            }
        )
        return original_get(job_id)

    client.get_job = fail_immediately  # type: ignore[method-assign]
    message = tools.clone("doomed")
    assert "Generation failed (NO_ACTIVE_PROFILE)" in message


def test_play_without_last_is_a_hint(tmp_path) -> None:
    tools = build_tools(StubClient(), tmp_path / "state.json")
    assert "clone(text)" in tools.play("last")


def test_play_last_uses_saved_path_and_player(tmp_path) -> None:
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF")
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"last_audio_path": str(clip)}))
    played: list[Path] = []

    def fake_player(path: Path) -> None:
        played.append(path)

    tools = build_tools(StubClient(), state, player=fake_player)
    message = tools.play("last")
    assert played == [clip]
    assert "Playing" in message


def test_play_failure_is_reported(tmp_path) -> None:
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF")
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"last_audio_path": str(clip)}))

    def broken_player(path: Path) -> None:
        raise PlaybackError("no audio player found")

    tools = build_tools(StubClient(), state, player=broken_player)
    assert "Playback failed" in tools.play("last")


def test_build_mcp_registers_three_tools() -> None:
    client = StubClient()
    tools = build_tools(client, Path("/tmp/voicemcp-test-state.json"))
    server = build_mcp(tools)

    import anyio

    async def list_tools() -> list[str]:
        result = await server.list_tools()
        return [tool.name for tool in result]

    names = anyio.run(list_tools)
    assert sorted(names) == ["clone", "play", "set_audio_sample"]
