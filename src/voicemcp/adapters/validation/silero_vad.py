"""Silero VAD speech presence check.

Requires the [vad] extra (torch + silero-vad). Imported lazily so the
core package stays installable without torch.
"""

from pathlib import Path

from voicemcp.domain.errors import ErrorCode
from voicemcp.domain.models import ValidationResult, accepted, rejected


class SileroSpeechPresenceCheck:
    def __init__(
        self,
        *,
        min_speech_seconds: float = 2.0,
        speech_ratio_threshold: float = 0.25,
    ) -> None:
        try:
            import torch
            from silero_vad import get_speech_timestamps, load_silero_vad
        except ImportError as exc:
            raise ImportError(
                "SileroSpeechPresenceCheck needs the [vad] extra: pip install 'voicemcp[vad]'"
            ) from exc
        self._torch = torch
        self._get_speech_timestamps = get_speech_timestamps
        self._model = load_silero_vad()
        self._min_speech_seconds = min_speech_seconds
        self._ratio_threshold = speech_ratio_threshold

    def check(self, wav_path: Path) -> ValidationResult:
        import torchaudio  # local import: only needed when actually checking

        wav, sr = torchaudio.load(str(wav_path))
        speech = self._get_speech_timestamps(wav, self._model, sampling_rate=sr)
        total_speech_s = sum((seg["end"] - seg["start"]) / sr for seg in speech)
        duration_s = wav.shape[-1] / sr
        ratio = total_speech_s / duration_s if duration_s > 0 else 0.0
        metrics = {
            "speech_ratio": round(ratio, 3),
            "total_speech_s": round(total_speech_s, 2),
        }
        if ratio < self._ratio_threshold or total_speech_s < self._min_speech_seconds:
            return rejected(
                ErrorCode.NO_SPEECH,
                f"silero found {total_speech_s:.1f}s of speech (ratio {ratio:.2f})",
                metrics,
            )
        return accepted("silero found speech", metrics)
