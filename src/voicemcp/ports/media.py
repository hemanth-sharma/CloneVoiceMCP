"""Media processing port: extracting the usable sample from an upload."""

from pathlib import Path
from typing import Protocol


class MediaProcessor(Protocol):
    def extract_sample(self, source: Path, seconds: int, out_dir: Path) -> Path:
        """Cut the first `seconds` of `source` into a mono 16 kHz WAV.

        Implementations decide how to handle a source shorter than the
        requested length; the result is always a WAV file in `out_dir`.
        """
        ...
