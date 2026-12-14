"""Clone submission: 202 flow, idempotency, backpressure, polling, audio."""

import time

from fastapi.testclient import TestClient

from voicemcp.api.app import create_app
from voicemcp.api.deps import build_container
from voicemcp.config import Settings


def test_submit_returns_202_with_poll_url(client, add_profile) -> None:
    add_profile()
    response = client.post("/v1/clones", json={"text": "hello world"})
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "queued"
    assert body["replayed"] is False
    assert body["poll_url"] == f"/v1/jobs/{body['job_id']}"
    assert response.headers["Location"] == body["poll_url"]


def test_submit_without_profile_is_404(client) -> None:
    response = client.post("/v1/clones", json={"text": "hello"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NO_ACTIVE_PROFILE"


def test_idempotent_replay_returns_same_job_with_200(client, add_profile) -> None:
    add_profile()
    key = {"Idempotency-Key": "client-key-1"}
    first = client.post("/v1/clones", json={"text": "same text"}, headers=key)
    assert first.status_code == 202
    second = client.post("/v1/clones", json={"text": "same text"}, headers=key)
    assert second.status_code == 200
    assert second.json()["job_id"] == first.json()["job_id"]
    assert second.json()["replayed"] is True


def test_same_key_different_text_is_409(client, add_profile) -> None:
    add_profile()
    key = {"Idempotency-Key": "client-key-2"}
    client.post("/v1/clones", json={"text": "first"}, headers=key)
    conflict = client.post("/v1/clones", json={"text": "second"}, headers=key)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "PAYLOAD_MISMATCH"


def test_empty_text_is_422(client, add_profile) -> None:
    add_profile()
    response = client.post("/v1/clones", json={"text": "   "})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_text_over_limit_is_422(client, add_profile) -> None:
    add_profile()
    response = client.post("/v1/clones", json={"text": "x" * 2001})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "TEXT_TOO_LONG"


def test_full_queue_is_429_with_retry_after(tmp_path) -> None:
    container = build_container(
        Settings(
            data_dir=tmp_path / "data",
            queue_size=1,
            inline_worker=False,
            cors_origins=[],
        )
    )
    client = TestClient(create_app(container))
    client.post(
        "/v1/profiles",
        files={"file": ("s.wav", _wav(), "audio/wav")},
        data={"consent": "true"},
    )
    first = client.post("/v1/clones", json={"text": "one"})  # fills the slot
    assert first.status_code == 202
    second = client.post("/v1/clones", json={"text": "two"})
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "QUEUE_FULL"
    assert int(second.headers["Retry-After"]) > 0


def test_job_lifecycle_poll_then_download(client, add_profile, container) -> None:
    add_profile()
    submitted = client.post("/v1/clones", json={"text": "read this aloud"})
    job_id = submitted.json()["job_id"]

    # the inline worker is disabled in tests; the runner is what a worker
    # process would call
    assert container.runner.process_one(job_id) is True

    job = client.get(f"/v1/jobs/{job_id}")
    assert job.status_code == 200
    body = job.json()
    assert body["status"] == "succeeded"
    assert body["attempts"] == 1
    # the url points at the generated clip, not the job id
    assert body["audio_url"] and body["audio_url"].startswith("/v1/audio/")

    audio = client.get(body["audio_url"])
    assert audio.status_code == 200
    assert audio.headers["content-type"].startswith("audio/wav")
    assert len(audio.content) > 1000

    download = client.get(body["audio_url"], params={"download": "true"})
    assert "attachment" in download.headers["content-disposition"]


def test_job_not_found(client) -> None:
    response = client.get("/v1/jobs/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_audio_not_found(client) -> None:
    response = client.get("/v1/audio/0000000000000000000000000000dead.wav")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "AUDIO_NOT_FOUND"


def test_failed_job_reports_engine_error(client, add_profile, container) -> None:
    class ExplodingEngine:
        name = "exploding"

        def synthesize(self, text, sample_wav):
            raise RuntimeError("model exploded")

    add_profile()
    container.runner.engine = ExplodingEngine()
    container.runner.max_attempts = 1  # no retries: fail immediately
    submitted = client.post("/v1/clones", json={"text": "boom"})
    job_id = submitted.json()["job_id"]
    container.runner.process_one(job_id)

    job = client.get(f"/v1/jobs/{job_id}")
    assert job.json()["status"] == "failed"
    assert job.json()["error"]["code"] == "ENGINE_FAILED"


def test_inline_worker_drains_queue(tmp_path) -> None:
    container = build_container(
        Settings(
            data_dir=tmp_path / "data",
            inline_worker=True,
            worker_poll_seconds=0.05,
            cors_origins=[],
        )
    )
    with TestClient(create_app(container)) as client:
        client.post(
            "/v1/profiles",
            files={"file": ("s.wav", _wav(), "audio/wav")},
            data={"consent": "true"},
        )
        submitted = client.post("/v1/clones", json={"text": "inline flow"})
        job_id = submitted.json()["job_id"]

        for _ in range(100):
            job = client.get(f"/v1/jobs/{job_id}")
            if job.json()["status"] == "succeeded":
                break
            time.sleep(0.05)
        assert job.json()["status"] == "succeeded", job.json()


def _wav() -> bytes:
    from tests.fakes import speech_wav_bytes

    return speech_wav_bytes(3.0)


def test_rate_limit_429_per_client(tmp_path) -> None:
    from fastapi.testclient import TestClient as _TC

    container = build_container(
        Settings(
            data_dir=tmp_path / "data",
            rate_limit_per_minute=2,
            inline_worker=False,
            cors_origins=[],
        )
    )
    client = _TC(create_app(container))
    client.post(
        "/v1/profiles",
        files={"file": ("s.wav", _wav(), "audio/wav")},
        data={"consent": "true"},
    )
    assert client.post("/v1/clones", json={"text": "one"}).status_code == 202
    assert client.post("/v1/clones", json={"text": "two"}).status_code == 202
    third = client.post("/v1/clones", json={"text": "three"})
    assert third.status_code == 429
    assert third.json()["error"]["code"] == "RATE_LIMITED"
    assert int(third.headers["Retry-After"]) > 0
