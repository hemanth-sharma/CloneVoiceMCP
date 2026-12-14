"""Domain errors and the stable machine-readable codes they map to.

The API layer translates these into the JSON error envelope; the codes are
part of the public contract and should not be renamed casually.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    NO_SPEECH = "NO_SPEECH"
    MULTIPLE_SPEAKERS = "MULTIPLE_SPEAKERS"
    UNSUPPORTED_MEDIA = "UNSUPPORTED_MEDIA"
    SAMPLE_TOO_SHORT = "SAMPLE_TOO_SHORT"
    TEXT_TOO_LONG = "TEXT_TOO_LONG"
    INVALID_REQUEST = "INVALID_REQUEST"
    NO_ACTIVE_PROFILE = "NO_ACTIVE_PROFILE"
    RATE_LIMITED = "RATE_LIMITED"
    QUEUE_FULL = "QUEUE_FULL"
    CONSENT_REQUIRED = "CONSENT_REQUIRED"
    PAYLOAD_MISMATCH = "PAYLOAD_MISMATCH"
    JOB_NOT_FOUND = "JOB_NOT_FOUND"
    AUDIO_NOT_FOUND = "AUDIO_NOT_FOUND"
    UPLOAD_TOO_LARGE = "UPLOAD_TOO_LARGE"
    ILLEGAL_TRANSITION = "ILLEGAL_TRANSITION"
    ENGINE_FAILED = "ENGINE_FAILED"
    INTERNAL = "INTERNAL"


# What the frontend feeds to speechSynthesis when a request fails. Kept next
# to the codes so new errors can't ship without a spoken explanation.
SPOKEN_DEFAULTS: dict[ErrorCode, str] = {
    ErrorCode.NO_SPEECH: (
        "I could not hear any speech in that recording. "
        "Please try again, a bit closer to the microphone."
    ),
    ErrorCode.MULTIPLE_SPEAKERS: (
        "That sample seems to contain more than one voice. A single clean speaker works best."
    ),
    ErrorCode.UNSUPPORTED_MEDIA: ("That file type is not supported. Please upload audio or video."),
    ErrorCode.SAMPLE_TOO_SHORT: ("That sample is too short. A few seconds of speech are needed."),
    ErrorCode.TEXT_TOO_LONG: "That text is too long for one request.",
    ErrorCode.INVALID_REQUEST: "That request was missing something it needed.",
    ErrorCode.NO_ACTIVE_PROFILE: ("There is no voice sample yet. Record or upload one first."),
    ErrorCode.RATE_LIMITED: "Too many requests right now, please wait a moment.",
    ErrorCode.QUEUE_FULL: "The system is busy. Please try again shortly.",
    ErrorCode.CONSENT_REQUIRED: (
        "Voice cloning needs consent from the person speaking in the sample."
    ),
    ErrorCode.PAYLOAD_MISMATCH: ("That request key was already used for different text."),
    ErrorCode.JOB_NOT_FOUND: "I could not find that job.",
    ErrorCode.AUDIO_NOT_FOUND: "That audio clip does not exist or expired.",
    ErrorCode.UPLOAD_TOO_LARGE: "That file is too large.",
    ErrorCode.ILLEGAL_TRANSITION: "The job moved into a state it cannot leave from.",
    ErrorCode.ENGINE_FAILED: "Speech generation failed. Please try again.",
    ErrorCode.INTERNAL: "Something went wrong on our side.",
}


class DomainError(Exception):
    """Base class for every error the application layer raises on purpose."""

    code = ErrorCode.INTERNAL
    http_status = 500

    def __init__(self, message: str, *, spoken_message: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.spoken_message = spoken_message or SPOKEN_DEFAULTS[self.code]


class NoSpeechError(DomainError):
    code = ErrorCode.NO_SPEECH
    http_status = 422


class MultipleSpeakersError(DomainError):
    code = ErrorCode.MULTIPLE_SPEAKERS
    http_status = 422


class UnsupportedMediaError(DomainError):
    code = ErrorCode.UNSUPPORTED_MEDIA
    http_status = 415


class SampleTooShortError(DomainError):
    code = ErrorCode.SAMPLE_TOO_SHORT
    http_status = 422


class TextTooLongError(DomainError):
    code = ErrorCode.TEXT_TOO_LONG
    http_status = 422


class InvalidRequestError(DomainError):
    code = ErrorCode.INVALID_REQUEST
    http_status = 422


class NoActiveProfileError(DomainError):
    code = ErrorCode.NO_ACTIVE_PROFILE
    http_status = 404


class RateLimitedError(DomainError):
    code = ErrorCode.RATE_LIMITED
    http_status = 429


class QueueFullError(DomainError):
    code = ErrorCode.QUEUE_FULL
    http_status = 429


class ConsentRequiredError(DomainError):
    code = ErrorCode.CONSENT_REQUIRED
    http_status = 403


class PayloadMismatchError(DomainError):
    code = ErrorCode.PAYLOAD_MISMATCH
    http_status = 409


class JobNotFoundError(DomainError):
    code = ErrorCode.JOB_NOT_FOUND
    http_status = 404


class AudioNotFoundError(DomainError):
    code = ErrorCode.AUDIO_NOT_FOUND
    http_status = 404


class UploadTooLargeError(DomainError):
    code = ErrorCode.UPLOAD_TOO_LARGE
    http_status = 413


class IllegalTransitionError(DomainError):
    code = ErrorCode.ILLEGAL_TRANSITION
    http_status = 500


class EngineError(DomainError):
    code = ErrorCode.ENGINE_FAILED
    http_status = 500
