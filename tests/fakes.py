"""Shared test helpers: controllable clocks and small fake builders."""

from datetime import UTC, datetime, timedelta

from voicemcp.domain.models import VoiceProfile


class FakeClock:
    """Datetime clock the test advances manually."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self._now

    def advance(self, **kwargs: float) -> None:
        self._now += timedelta(**kwargs)


class FakeMonotonic:
    """Float clock for queue leases, advanced manually."""

    def __init__(self, start: float = 1000.0) -> None:
        self._now = start

    def __call__(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


def make_profile(*, active: bool = True, profile_id: str | None = None) -> VoiceProfile:
    return VoiceProfile(
        id=profile_id or "prof123",
        sample_key="00000000000000000000000000000000.wav",
        sample_duration_s=20.0,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        consent_confirmed=True,
        active=active,
    )
