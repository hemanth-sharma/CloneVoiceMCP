"""ffmpeg adapter tests against real binaries (marked slow)."""

import subprocess

import pytest

from voicemcp.adapters._synth import write_silence_wav, write_speech_wav
from voicemcp.adapters.media.ffmpeg import FFmpegMediaProcessor
from voicemcp.domain.errors import UnsupportedMediaError

pytestmark = pytest.mark.slow


@pytest.fixture()
def ffmpeg_available() -> None:
    if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0:
        pytest.skip("ffmpeg not installed")


def test_extracts_first_n_seconds_to_mono_16k(tmp_path, ffmpeg_available) -> None:
    src = tmp_path / "long.wav"
    write_speech_wav(src, 6.0)
    info = FFmpegMediaProcessor().extract_sample(src, 2, tmp_path / "out")
    assert info.path.is_file()
    assert abs(info.duration_s - 2.0) < 0.2

    import wave

    with wave.open(str(info.path), "rb") as w:
        assert w.getframerate() == 16000
        assert w.getnchannels() == 1


def test_source_shorter_than_requested_returns_whole_file(tmp_path, ffmpeg_available) -> None:
    src = tmp_path / "short.wav"
    write_speech_wav(src, 1.0)
    info = FFmpegMediaProcessor().extract_sample(src, 20, tmp_path / "out")
    assert abs(info.duration_s - 1.0) < 0.2


def test_undecodable_bytes_raise_unsupported(tmp_path, ffmpeg_available) -> None:
    # RIFF header to pass sniffing, garbage afterwards to fail decoding
    garbage = b"RIFF" + b"\x00" * 4 + b"WAVEfmt" + b"\xff" * 200
    src = tmp_path / "broken.wav"
    src.write_bytes(garbage)
    with pytest.raises(UnsupportedMediaError):
        FFmpegMediaProcessor().extract_sample(src, 2, tmp_path / "out")


def test_silence_clip_passes_through(tmp_path, ffmpeg_available) -> None:
    src = tmp_path / "silence.wav"
    write_silence_wav(src, 3.0)
    info = FFmpegMediaProcessor().extract_sample(src, 2, tmp_path / "out")
    assert abs(info.duration_s - 2.0) < 0.2
