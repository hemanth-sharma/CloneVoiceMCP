"""Ops endpoints: healthz, readyz, metrics exposition."""


def test_healthz(client) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}


def test_readyz_ok(client) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "queue_depth" in response.json()


def test_metrics_exposes_request_counter(client) -> None:
    client.get("/healthz")
    body = client.get("/metrics").text
    assert "voicemcp_http_requests_total" in body
    assert "voicemcp_queue_depth" in body
    # one request happened, and it was logged with a route template
    line = next(v for v in body.splitlines() if "voicemcp_http_requests_total" in v)
    assert 'path="/healthz"' in line
    assert 'status="200"' in line


def test_openapi_is_generated(client) -> None:
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    for path in (
        "/v1/profiles",
        "/v1/profiles/active",
        "/v1/clones",
        "/v1/jobs/{job_id}",
        "/v1/audio/{audio_id}",
        "/healthz",
        "/readyz",
        "/metrics",
    ):
        assert path in paths, path


def test_metrics_include_job_and_rejection_counters(client, add_profile, container) -> None:
    class ExplodingEngine:
        name = "exploding"

        def synthesize(self, text, sample_wav):
            raise RuntimeError("boom")

    add_profile()
    container.runner.engine = ExplodingEngine()
    container.runner.max_attempts = 1
    submitted = client.post("/v1/clones", json={"text": "boom"})
    container.runner.process_one(submitted.json()["job_id"])
    client.get("/v1/jobs/does-not-exist")  # 404 -> rejection counter

    body = client.get("/metrics").text
    assert 'voicemcp_jobs_total{status="failed"}' in body
    assert 'voicemcp_rejections_total{code="JOB_NOT_FOUND"}' in body
    assert "voicemcp_job_duration_seconds" in body
