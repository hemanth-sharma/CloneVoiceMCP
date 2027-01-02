"""Engine selection from config."""

import sys

import pytest

from voicemcp.bootstrap import build_engine


def test_fake_engine_is_default() -> None:
    engine = build_engine("fake")
    assert engine.name == "fake"


def test_chatterbox_without_extra_fails_with_install_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # None in sys.modules makes the import fail even where the extra is installed
    monkeypatch.setitem(sys.modules, "chatterbox", None)
    with pytest.raises(ValueError, match=r"\[tts\]"):
        build_engine("chatterbox")


def test_unknown_engine_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown engine"):
        build_engine("elevenlabs")
