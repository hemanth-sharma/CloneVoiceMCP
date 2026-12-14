"""End-to-end upload validation with real ffmpeg + energy VAD.

Marked slow: needs ffmpeg and espeak (clips are synthesized on the fly).
These tests wire their own container on purpose: real media processor and
real validator, unlike the default fake-backed fixtures in conftest.
"""

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voicemcp.api.app import create_app
from voicemcp.api.deps import build_container
from voicemcp.config import Settings

pytestmark = pytest.mark.slow


def espeak_speech(tmp_path: Path, text: str, seconds: float = 6.0) -> bytes:
    """Real speech clip: espeak to wav, normalize to mono 16k via ffmpeg."""
    raw = tmp_path / "raw.wav"
    subprocess.run(
        ["espeak", "-v", "en-us", "-s", "150", "-w", str(raw), text],
        check=True,
        capture_output=True,
    )
    out = tmp_path / "norm.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(raw),
            "-t",
            str(seconds),
            "-ac",
            "1",
            "-ar",
            "16000",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out.read_bytes()


def espeak_two_speakers(tmp_path: Path, seconds: float = 6.0) -> bytes:
    a = tmp_path / "a.wav"
    b = tmp_path / "b.wav"
    subprocess.run(
        [
            "espeak",
            "-v",
            "en-us",
            "-s",
            "150",
            "-w",
            str(a),
            ("The sky above the port was the color of television, tuned to a dead channel."),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "espeak",
            "-v",
            "en+f2",
            "-s",
            "140",
            "-w",
            str(b),
            ("It was a bright cold day in April, and the clocks were striking thirteen."),
        ],
        check=True,
        capture_output=True,
    )
    out = tmp_path / "mix.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(a),
            "-i",
            str(b),
            "-filter_complex",
            "amix=inputs=2:duration=longest",
            "-t",
            str(seconds),
            "-ac",
            "1",
            "-ar",
            "16000",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out.read_bytes()


@pytest.fixture()
def client(tmp_path):
    container = build_container(
        Settings(
            data_dir=tmp_path / "data",
            validator="auto",
            media_processor="ffmpeg",
            inline_worker=False,
            cors_origins=[],
        )
    )
    return TestClient(create_app(container))


@pytest.fixture()
def tools():
    for binary in ("ffmpeg", "espeak"):
        if shutil.which(binary) is None:
            pytest.skip(f"{binary} not installed")


def test_upload_real_speech_is_accepted(client, tmp_path, tools) -> None:
    clip = espeak_speech(
        tmp_path,
        ("Hello, this is my voice recording a short sample for the cloning service today."),
    )
    response = client.post(
        "/v1/profiles",
        files={"file": ("me.wav", clip, "audio/wav")},
        data={"consent": "true"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    # espeak clip is ~7s; sample_seconds=20 keeps it whole
    assert 5.0 < body["sample_duration_s"] < 8.0


def test_upload_silence_is_rejected_no_speech(client, tmp_path, tools) -> None:
    silence = tmp_path / "silence.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono",
            "-t",
            "4",
            str(silence),
        ],
        check=True,
        capture_output=True,
    )
    response = client.post(
        "/v1/profiles",
        files={"file": ("silence.wav", silence.read_bytes(), "audio/wav")},
        data={"consent": "true"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "NO_SPEECH"


def test_upload_video_file_is_accepted_with_audio(client, tmp_path, tools) -> None:
    """Video input (with an audio track) must work - that is F1."""
    from tests.fakes import speech_wav_bytes

    audio = tmp_path / "tone.wav"
    audio.write_bytes(speech_wav_bytes(4.0))
    video = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=4",
            "-i",
            str(audio),
            "-shortest",
            str(video),
        ],
        check=True,
        capture_output=True,
    )
    response = client.post(
        "/v1/profiles",
        files={"file": ("clip.mp4", video.read_bytes(), "video/mp4")},
        data={"consent": "true"},
    )
    assert response.status_code == 201, response.text
    # extracted from the mp4's audio track, truncated at sample_seconds
    assert response.json()["sample_duration_s"] <= 20.0


def test_two_speakers_rejected_with_resemblyzer(client, tmp_path, tools) -> None:
    """Only meaningful when torch+resemblyzer are installed; otherwise the
    speaker check is skipped and this becomes a documented gap."""
    try:
        import resemblyzer  # noqa: F401
    except ImportError:
        pytest.skip("resemblyzer not installed - speaker check inactive")

    clip = espeak_two_speakers(tmp_path)
    response = client.post(
        "/v1/profiles",
        files={"file": ("two.wav", clip, "audio/wav")},
        data={"consent": "true"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MULTIPLE_SPEAKERS"
