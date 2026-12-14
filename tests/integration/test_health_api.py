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
