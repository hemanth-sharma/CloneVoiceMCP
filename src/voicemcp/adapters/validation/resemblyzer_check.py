"""Single-speaker check via Resemblyzer embeddings.

Sliding windows are embedded and compared to the median embedding; a
window that sits far from the median means a second voice. Tuned on the
labeled clips in tests/fixtures - see docs/benchmarks.md.

Requires the [speaker] extra (torch + resemblyzer), imported lazily.
"""

from pathlib import Path

from voicemcp.domain.errors import ErrorCode
from voicemcp.domain.models import ValidationResult, accepted, rejected


class ResemblyzerSpeakerCheck:
    def __init__(
        self,
        *,
        window_s: float = 1.5,
        step_s: float = 0.75,
        min_similarity: float = 0.68,
    ) -> None:
        try:
            import numpy as np
            from resemblyzer import VoiceEncoder, preprocess_wav
        except ImportError as exc:
            raise ImportError(
                "ResemblyzerSpeakerCheck needs the [speaker] extra: pip install 'voicemcp[speaker]'"
            ) from exc
        self._np = np
        self._encoder = VoiceEncoder()
        self._preprocess = preprocess_wav
        self._window_s = window_s
        self._step_s = step_s
        self._min_similarity = min_similarity

    def check(self, wav_path: Path) -> ValidationResult:
        np = self._np
        wav = self._preprocess(str(wav_path))
        window = int(self._window_s * 16000)
        step = int(self._step_s * 16000)
        embeddings = []
        for start in range(0, max(1, len(wav) - window), step):
            chunk = wav[start : start + window]
            if len(chunk) < window // 2:
                continue
            embeddings.append(self._encoder.embed_utterance(chunk))
        if len(embeddings) < 2:
            # too little material to compare - leave the decision to VAD
            return accepted("not enough windows for a speaker check")

        matrix = np.stack(embeddings)
        median = np.median(matrix, axis=0)
        sims = matrix @ median / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(median) + 1e-9)
        min_sim = float(sims.min())
        metrics = {
            "speaker_min_similarity": round(min_sim, 3),
            "speaker_windows": float(len(embeddings)),
        }
        if min_sim < self._min_similarity:
            return rejected(
                ErrorCode.MULTIPLE_SPEAKERS,
                f"window similarity {min_sim:.2f} below threshold {self._min_similarity:.2f}",
                metrics,
            )
        return accepted("single speaker", metrics)
