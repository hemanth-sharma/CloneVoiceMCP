import io
import wave

from voicemcp.adapters.tts.fake import FakeEngine


def test_output_is_valid_mono_16k_wav(tmp_path) -> None:
    engine = FakeEngine()
    clip = engine.synthesize("hello there", tmp_path / "sample.wav")
    with wave.open(io.BytesIO(clip.content), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getframerate() == 16000
        assert w.getsampwidth() == 2
        assert w.getnframes() > 0
    assert clip.format == "wav"
    assert clip.duration_s > 0.4


def test_duration_grows_with_text() -> None:
    engine = FakeEngine()
    short = engine.synthesize("hi", __file__)
    long = engine.synthesize("hi " * 120, __file__)
    assert long.duration_s > short.duration_s


def test_same_text_is_deterministic(tmp_path) -> None:
    engine = FakeEngine()
    a = engine.synthesize("deterministic please", tmp_path / "s.wav")
    b = engine.synthesize("deterministic please", tmp_path / "s.wav")
    assert a.content == b.content
