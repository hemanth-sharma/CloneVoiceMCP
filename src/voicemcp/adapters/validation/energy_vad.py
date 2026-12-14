"""Energy-based speech presence check: RMS level per frame vs threshold.

The cheap, dependency-free fallback used when torch/Silero is not
installed. It cannot tell hum from speech reliably - that honesty belongs
in the README and the metrics.
"""

from pathlib import Path

from voicemcp.adapters._synth import frame_dbfs
from voicemcp.domain.errors import ErrorCode
from voicemcp.domain.models import ValidationResult, accepted, rejected


class EnergySpeechPresenceCheck:
    def __init__(
        self,
        *,
        min_speech_seconds: float = 2.0,
        speech_ratio_threshold: float = 0.25,
        speech_dbfs_threshold: float = -45.0,
        frame_s: float = 0.03,
    ) -> None:
        self._min_speech_seconds = min_speech_seconds
        self._ratio_threshold = speech_ratio_threshold
        self._dbfs_threshold = speech_dbfs_threshold
        self._frame_s = frame_s

    def check(self, wav_path: Path) -> ValidationResult:
        levels = frame_dbfs(wav_path, self._frame_s)
        if not levels:
            return rejected(ErrorCode.NO_SPEECH, "sample contains no frames")
        speech_frames = sum(1 for db in levels if db > self._dbfs_threshold)
        ratio = speech_frames / len(levels)
        total_speech_s = speech_frames * self._frame_s
        metrics = {
            "speech_ratio": round(ratio, 3),
            "total_speech_s": round(total_speech_s, 2),
            "frame_count": float(len(levels)),
        }
        if ratio < self._ratio_threshold or total_speech_s < self._min_speech_seconds:
            return rejected(
                ErrorCode.NO_SPEECH,
                f"speech ratio {ratio:.2f} below threshold "
                f"{self._ratio_threshold:.2f} "
                f"(speech {total_speech_s:.1f}s < {self._min_speech_seconds:.1f}s)",
                metrics,
            )
        return accepted("energy VAD found enough speech", metrics)
