"""Composite validator: run checks in order, stop at the first rejection.

Order matters: duration is free and rejects before any analysis runs.
Each check carries its own metrics so the accuracy benchmark can build a
confusion matrix from reasons, not just booleans.
"""

from pathlib import Path
from typing import Protocol

from voicemcp.adapters._synth import wav_duration
from voicemcp.domain.errors import ErrorCode
from voicemcp.domain.models import (
    ValidationResult,
    accepted,
    rejected,
)


class SampleCheck(Protocol):
    def check(self, wav_path: Path) -> ValidationResult: ...


class DurationCheck:
    """Reject samples shorter than the configured minimum, before VAD."""

    def __init__(self, min_seconds: float) -> None:
        self._min_seconds = min_seconds

    def check(self, wav_path: Path) -> ValidationResult:
        duration = wav_duration(wav_path)
        metrics = {"duration_s": round(duration, 2)}
        if duration < self._min_seconds:
            return rejected(
                ErrorCode.SAMPLE_TOO_SHORT,
                f"sample is {duration:.1f}s, need at least {self._min_seconds:.1f}s",
                metrics,
            )
        return accepted("duration ok", metrics)


class CompositeValidator:
    def __init__(self, checks: list[SampleCheck]) -> None:
        self._checks = checks

    def validate(self, wav_path: Path) -> ValidationResult:
        metrics: dict[str, float] = {}
        for check in self._checks:
            result = check.check(wav_path)
            metrics.update(result.metrics)
            if not result.ok:
                return ValidationResult(
                    ok=False,
                    code=result.code,
                    reason=result.reason,
                    spoken_message=result.spoken_message,
                    metrics=metrics,
                )
        return accepted("all checks passed", metrics)
