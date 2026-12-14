"""MCP tool implementations: thin wrappers around the REST API.

No business logic here - parse arguments, call the API client, format a
short result a model can act on. The tool functions are plain callables
so tests can drive them without the MCP protocol layer.
"""

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from voicemcp.adapters.api_client import ApiError, VoicemcpApiClient
from voicemcp.mcp_server.playback import PlaybackError, play_file


@dataclass
class McpTools:
    set_audio_sample: Callable[[str], str]
    clone: Callable[[str], str]
    play: Callable[[str], str]


def idempotency_key_for(text: str) -> str:
    # deterministic per text: if a model retries clone with the same text,
    # the API replays the existing job instead of generating twice
    return uuid.uuid5(uuid.NAMESPACE_URL, "voicemcp:clone:" + text).hex


def _format_error(exc: ApiError) -> str:
    return f"Error {exc.code}: {exc.message}"


def _read_state(state_path: Path) -> dict:
    if state_path.is_file():
        return json.loads(state_path.read_text())
    return {}


def _write_state(state_path: Path, state: dict) -> None:
    state_path.write_text(json.dumps(state, indent=1))


def build_tools(
    api: VoicemcpApiClient,
    state_path: Path,
    *,
    player: Callable[[Path], None] = play_file,
    poll_timeout_s: float = 120.0,
    poll_interval_s: float = 1.0,
) -> McpTools:
    state_path.parent.mkdir(parents=True, exist_ok=True)

    def set_audio_sample(path: str) -> str:
        sample = Path(path).expanduser()
        if not sample.is_file():
            return (
                f"File not found: {path}. Pass an audio or video file that "
                "exists on this machine, e.g. /home/me/recording.m4a."
            )
        try:
            profile = api.upload_profile(sample)
        except ApiError as exc:
            return _format_error(exc)
        return (
            f"Voice sample accepted from {sample.name} "
            f"(profile {profile['id']}, {profile['sample_duration_s']:.1f}s). "
            "You can now call clone(text)."
        )

    def clone(text: str) -> str:
        key = idempotency_key_for(text)
        try:
            submitted = api.submit_clone(text, key)
            job_id = submitted["job_id"]

            deadline = time.monotonic() + poll_timeout_s
            delay = min(poll_interval_s, 0.5)
            info: dict | None = None
            while time.monotonic() < deadline:
                info = api.get_job(job_id)
                if info["status"] in ("succeeded", "failed"):
                    break
                time.sleep(delay)
                delay = min(delay * 2, 5.0)

            if info is None or info["status"] not in ("succeeded", "failed"):
                return (
                    f"Still generating after {poll_timeout_s:.0f}s. Job id: "
                    f"{job_id}. Check GET /v1/jobs/{job_id} later and call "
                    "play with the audio path once it succeeded."
                )
            if info["status"] == "failed":
                error = info.get("error") or {}
                return (
                    f"Generation failed ({error.get('code', 'UNKNOWN')}): "
                    f"{error.get('message', 'no details')}"
                )

            audio_url = info["audio_url"]
            clips_dir = state_path.parent / "clips"
            dest = api.download_audio(audio_url, clips_dir)
            state = _read_state(state_path)
            state.update(
                last_audio_path=str(dest),
                last_audio_id=Path(audio_url).name,
                last_job_id=job_id,
            )
            _write_state(state_path, state)
            return f"Generated audio ready: {dest} - call play('last') to hear it."
        except ApiError as exc:
            return _format_error(exc)

    def play(target: str = "last") -> str:
        if target == "last":
            saved = _read_state(state_path).get("last_audio_path")
            if not saved:
                return "No generated clip yet - call clone(text) first."
            clip = Path(saved)
        else:
            clip = Path(target).expanduser()
        if not clip.is_file():
            return f"File not found: {clip}"
        try:
            player(clip)
        except PlaybackError as exc:
            return f"Playback failed: {exc}"
        return f"Playing {clip}"

    return McpTools(
        set_audio_sample=set_audio_sample,
        clone=clone,
        play=play,
    )
