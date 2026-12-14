"""Fake validator: returns a canned result so services are testable."""

from pathlib import Path

from voicemcp.domain.models import ValidationResult, accepted


class FakeValidator:
    def __init__(self, result: ValidationResult | None = None) -> None:
        self._result = result
        self.calls: list[Path] = []

    def validate(self, wav_path: Path) -> ValidationResult:
        self.calls.append(wav_path)
        if self._result is not None:
            return self._result
        return accepted("fake validator always passes")
