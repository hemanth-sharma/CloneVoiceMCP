"""Upload path: consent, sniffing, size cap, validation rejections."""

from tests.fakes import speech_wav_bytes
from voicemcp.adapters.validation.fake import FakeValidator
from voicemcp.domain.errors import ErrorCode
from voicemcp.domain.models import rejected


def test_upload_creates_active_profile(client, add_profile) -> None:
    response = add_profile()
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["consent_confirmed"] is True
    assert body["active"] is True

    active = client.get("/v1/profiles/active")
    assert active.status_code == 200
    assert active.json()["id"] == body["id"]


def test_active_profile_404_before_any_upload(client) -> None:
    response = client.get("/v1/profiles/active")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NO_ACTIVE_PROFILE"
    assert "spoken_message" in response.json()["error"]


def test_consent_is_enforced_by_the_api(client) -> None:
    response = client.post(
        "/v1/profiles",
        files={"file": ("sample.wav", speech_wav_bytes(2.0), "audio/wav")},
        data={"consent": "false"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CONSENT_REQUIRED"


def test_consent_form_field_is_required(client) -> None:
    response = client.post(
        "/v1/profiles",
        files={"file": ("sample.wav", speech_wav_bytes(2.0), "audio/wav")},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_non_media_upload_is_rejected_by_sniffing(client) -> None:
    response = client.post(
        "/v1/profiles",
        files={"file": ("notes.txt", b"just some text", "text/plain")},
        data={"consent": "true"},
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "UNSUPPORTED_MEDIA"


def test_upload_size_cap(container, client) -> None:
    big = b"x" * (container.settings.max_upload_bytes + 1)
    response = client.post(
        "/v1/profiles",
        files={"file": ("big.wav", big, "audio/wav")},
        data={"consent": "true"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "UPLOAD_TOO_LARGE"


def test_no_speech_rejection_carries_spoken_message(client, add_profile) -> None:
    validator = FakeValidator(rejected(ErrorCode.NO_SPEECH, "speech ratio 0.00 below threshold"))
    response = add_profile(validator=validator)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "NO_SPEECH"
    assert error["spoken_message"]
    assert error["request_id"]


def test_multiple_speakers_rejection(client, add_profile) -> None:
    validator = FakeValidator(
        rejected(ErrorCode.MULTIPLE_SPEAKERS, "speaker similarity below threshold")
    )
    response = add_profile(validator=validator)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MULTIPLE_SPEAKERS"


def test_request_id_header_roundtrip(client) -> None:
    response = client.get("/healthz", headers={"X-Request-Id": "test-rid-123"})
    assert response.headers["x-request-id"] == "test-rid-123"
