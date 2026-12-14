"""Energy VAD and composite validator on synthetic clips."""

from pathlib import Path

from voicemcp.adapters._synth import write_silence_wav, write_speech_wav
from voicemcp.adapters.validation.composite import CompositeValidator, DurationCheck
from voicemcp.adapters.validation.energy_vad import EnergySpeechPresenceCheck
from voicemcp.domain.errors import ErrorCode


def speech_clip(tmp_path: Path, seconds: float = 4.0) -> Path:
    out = tmp_path / "speech.wav"
    write_speech_wav(out, seconds)
    return out


def test_speech_bursts_pass(tmp_path) -> None:
    result = EnergySpeechPresenceCheck().check(speech_clip(tmp_path))
    assert result.ok, result.reason
    assert result.metrics["speech_ratio"] > 0.5


def test_silence_is_rejected(tmp_path) -> None:
    clip = tmp_path / "silence.wav"
    write_silence_wav(clip, 4.0)
    result = EnergySpeechPresenceCheck().check(clip)
    assert not result.ok
    assert result.code is ErrorCode.NO_SPEECH
    assert result.metrics["speech_ratio"] < 0.05


def test_short_speech_is_rejected_on_total_seconds(tmp_path) -> None:
    clip = speech_clip(tmp_path, seconds=0.6)
    result = EnergySpeechPresenceCheck().check(clip)
    assert not result.ok
    assert result.code is ErrorCode.NO_SPEECH


def test_composite_short_circuits_on_duration(tmp_path) -> None:
    clip = speech_clip(tmp_path, seconds=0.5)  # below min duration
    validator = CompositeValidator([DurationCheck(1.0), EnergySpeechPresenceCheck()])
    result = validator.validate(clip)
    assert not result.ok
    assert result.code is ErrorCode.SAMPLE_TOO_SHORT


def test_composite_merges_metrics(tmp_path) -> None:
    clip = speech_clip(tmp_path, seconds=4.0)
    validator = CompositeValidator([DurationCheck(1.0), EnergySpeechPresenceCheck()])
    result = validator.validate(clip)
    assert result.ok
    assert "duration_s" in result.metrics
    assert "speech_ratio" in result.metrics
