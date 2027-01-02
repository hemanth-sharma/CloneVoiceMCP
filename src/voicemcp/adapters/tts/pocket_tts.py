"""Pocket TTS engine adapter (CPU-friendly voice cloning via pocket-tts)."""

from __future__ import annotations

import io
import threading
import wave
from pathlib import Path
from typing import Any

from voicemcp.domain.models import AudioClip


class PocketTtsEngine:
    name = "pocket"

    def __init__(self, *, fallback_voice: str = "alba") -> None:
        self._fallback_voice = fallback_voice
        self._model: Any = None
        self._lock = threading.Lock()
        self._voice_cache: dict[str, Any] = {}

    def _get_model(self) -> Any:
        if self._model is None:
            from pocket_tts import TTSModel

            self._model = TTSModel.load_model()
        return self._model

    def _get_voice_state(self, model: Any, sample_wav: Path) -> Any:
        if sample_wav.exists() and sample_wav.is_file():
            resolved = str(sample_wav.resolve())
            prompt = resolved
        else:
            resolved = self._fallback_voice
            prompt = self._fallback_voice

        if resolved not in self._voice_cache:
            self._voice_cache[resolved] = model.get_state_for_audio_prompt(prompt)
        return self._voice_cache[resolved]

    def synthesize(self, text: str, sample_wav: Path) -> AudioClip:
        import numpy as np  # only present with the [pocket] extra

        with self._lock:
            model = self._get_model()
            voice_state = self._get_voice_state(model, sample_wav)
            audio = model.generate_audio(voice_state, text)

            samples = audio.detach().cpu().numpy().reshape(-1)
            samples = np.clip(samples, -1.0, 1.0)
            pcm = (samples * 32767.0).astype("<i2")

            sample_rate = int(model.sample_rate)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(pcm.tobytes())

            duration_s = len(samples) / sample_rate
            return AudioClip(content=buf.getvalue(), duration_s=duration_s)
