"""Chatterbox TTS engine adapter (real model, heavy deps).

Imports torch/chatterbox lazily and loads the model on first synthesis so
importing this module is cheap (config validation only checks importability).
Chatterbox is MIT-licensed - see docs/adr/0002-tts-engine.md.
"""

import io
from pathlib import Path
from typing import Any

from voicemcp.domain.models import AudioClip


class ChatterboxEngine:
    name = "chatterbox"

    def __init__(
        self,
        *,
        device: str | None = None,
        exaggeration: float = 0.5,
        cfg_weight: float = 0.5,
    ) -> None:
        self._device = device
        self._exaggeration = exaggeration
        self._cfg_weight = cfg_weight
        self._model: Any = None  # loaded on first use; keeps API startup fast

    def synthesize(self, text: str, sample_wav: Path) -> AudioClip:
        import torch  # noqa: F401 - loaded so chatterbox sees a warm import
        import torchaudio
        from chatterbox.tts import ChatterboxTTS

        if self._model is None:
            self._model = ChatterboxTTS.from_pretrained(device=self._device)

        wav = self._model.generate(
            text,
            audio_prompt_path=str(sample_wav),
            exaggeration=self._exaggeration,
            cfg_weight=self._cfg_weight,
        )
        sample_rate = self._model.sr
        buf = io.BytesIO()
        torchaudio.save(buf, wav.detach().cpu(), sample_rate, format="wav")
        duration = wav.shape[-1] / sample_rate
        return AudioClip(content=buf.getvalue(), duration_s=duration)
