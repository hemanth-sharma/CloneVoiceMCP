"""Validation port: deciding whether a sample is usable for cloning."""

from pathlib import Path
from typing import Protocol

from voicemcp.domain.models import ValidationResult


class SampleValidator(Protocol):
    def validate(self, wav_path: Path) -> ValidationResult:
        """Return accept/reject for an extracted mono 16 kHz WAV sample."""
        ...
