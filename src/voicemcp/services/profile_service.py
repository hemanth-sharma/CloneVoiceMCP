"""CreateProfile use case: consent, upload limits, sniffing, validation.

The upload is written to a scratch dir, the sample is extracted, validated
and only then stored. Nothing user-controlled becomes a storage key.
"""

import tempfile
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from voicemcp.domain.errors import (
    ConsentRequiredError,
    ErrorCode,
    MultipleSpeakersError,
    NoSpeechError,
    SampleTooShortError,
    UnsupportedMediaError,
    UploadTooLargeError,
)
from voicemcp.domain.media import sniff_media_kind
from voicemcp.domain.models import ValidationResult, VoiceProfile
from voicemcp.ports.media import MediaProcessor
from voicemcp.ports.repo import ProfileRepository
from voicemcp.ports.storage import AudioStore
from voicemcp.ports.validation import SampleValidator

Clock = Callable[[], datetime]

_ERROR_BY_CODE = {
    ErrorCode.NO_SPEECH: NoSpeechError,
    ErrorCode.MULTIPLE_SPEAKERS: MultipleSpeakersError,
    ErrorCode.SAMPLE_TOO_SHORT: SampleTooShortError,
}


class ProfileService:
    def __init__(
        self,
        media: MediaProcessor,
        validator: SampleValidator,
        store: AudioStore,
        profiles: ProfileRepository,
        clock: Clock,
        *,
        sample_seconds: int,
        max_upload_bytes: int,
        tmp_root: Path,
    ) -> None:
        self._media = media
        # public so tests can swap the validator without rebuilding the
        # whole container
        self.validator = validator
        self._store = store
        self._profiles = profiles
        self._clock = clock
        self._sample_seconds = sample_seconds
        self._max_upload_bytes = max_upload_bytes
        self._tmp_root = tmp_root
        self._tmp_root.mkdir(parents=True, exist_ok=True)

    def create_from_upload(self, content: bytes, *, consent: bool) -> VoiceProfile:
        # consent is an API-level requirement, not a UI checkbox: the service
        # refuses regardless of what the frontend sent
        if not consent:
            raise ConsentRequiredError(
                "cloning requires consent=true from the person who owns the voice"
            )
        if len(content) > self._max_upload_bytes:
            raise UploadTooLargeError(
                f"upload is {len(content)} bytes, limit is {self._max_upload_bytes}"
            )
        kind = sniff_media_kind(content)
        if kind is None:
            raise UnsupportedMediaError(
                "upload does not look like audio or video (sniffed by content)"
            )

        with tempfile.TemporaryDirectory(dir=self._tmp_root) as scratch:
            work = Path(scratch)
            upload = work / f"upload.{kind.value}"
            upload.write_bytes(content)
            sample = self._media.extract_sample(upload, self._sample_seconds, work / "extracted")
            result = self.validator.validate(sample.path)
            if not result.ok:
                self._raise_validation(result)
            key = self._store.save(sample.path.read_bytes(), ext="wav")

        profile = VoiceProfile(
            id=uuid.uuid4().hex,
            sample_key=key,
            sample_duration_s=sample.duration_s,
            created_at=self._clock(),
            consent_confirmed=True,
        )
        self._profiles.add(profile)
        self._profiles.set_active(profile.id)
        # re-read: sqlite repos copy rows, so the local object may not
        # reflect the activation
        return self._profiles.get(profile.id) or profile

    def get_active(self) -> VoiceProfile:
        profile = self._profiles.get_active()
        if profile is None:
            raise KeyError("no active profile")
        return profile

    def _raise_validation(self, result: ValidationResult) -> None:
        if result.code is None:  # defensive: unknown codes fail loudly, not silently
            raise UnsupportedMediaError(result.reason)
        error_cls = _ERROR_BY_CODE.get(result.code)
        if error_cls is None:
            raise UnsupportedMediaError(result.reason)
        raise error_cls(result.reason, spoken_message=result.spoken_message)
