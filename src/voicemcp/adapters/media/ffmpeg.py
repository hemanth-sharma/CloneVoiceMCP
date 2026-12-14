"""ffmpeg media processor: first N seconds to mono 16 kHz WAV.

Argument list only (no shell interpolation), a hard timeout, and errors
surfaced as UnsupportedMediaError - ffmpeg failure on a sniffed-OK file
means the bytes are not decodable, which is how the API reports it.
"""

import subprocess
import uuid
from pathlib import Path

from voicemcp.adapters._synth import wav_duration
from voicemcp.domain.errors import UnsupportedMediaError
from voicemcp.domain.models import SampleInfo


class FFmpegMediaProcessor:
    def __init__(
        self,
        *,
        timeout_s: float = 30.0,
        ffmpeg_bin: str = "ffmpeg",
    ) -> None:
        self._timeout_s = timeout_s
        self._ffmpeg = ffmpeg_bin

    def extract_sample(self, source: Path, seconds: int, out_dir: Path) -> SampleInfo:
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"sample_{uuid.uuid4().hex[:12]}.wav"
        # -t on the output side truncates gracefully when the source is
        # shorter than requested; -vn drops video from uploaded clips
        cmd = [
            self._ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-t",
            str(seconds),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(out),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=self._timeout_s, check=False)
        except subprocess.TimeoutExpired as exc:
            raise UnsupportedMediaError(f"ffmpeg timed out after {self._timeout_s}s") from exc
        if proc.returncode != 0 or not out.is_file():
            stderr = proc.stderr.decode(errors="replace")[-300:]
            raise UnsupportedMediaError(f"ffmpeg could not decode upload: {stderr}")
        return SampleInfo(path=out, duration_s=wav_duration(out))
