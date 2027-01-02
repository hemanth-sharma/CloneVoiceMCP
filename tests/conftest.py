import os

import pytest
from fastapi.testclient import TestClient

from voicemcp.api.app import create_app
from voicemcp.api.deps import build_container
from voicemcp.config import Settings

# Keep the suite hermetic: a developer's .env or exported VOICEMCP_* variables
# must not switch on real adapters (ffmpeg, silero, pocket-tts) during tests.
Settings.model_config["env_file"] = None
for _name in [n for n in os.environ if n.upper().startswith("VOICEMCP_")]:
    del os.environ[_name]


@pytest.fixture()
def container(tmp_path):
    return build_container(
        Settings(
            data_dir=tmp_path / "data",
            queue_size=8,
            max_upload_mb=1,
            inline_worker=False,
            cors_origins=[],
        )
    )


@pytest.fixture()
def client(container):
    return TestClient(create_app(container))


@pytest.fixture()
def add_profile(client, container):
    """Upload a small speech sample through the real endpoint."""

    def _add(consent: bool = True, validator=None) -> dict:
        from tests.fakes import speech_wav_bytes

        if validator is not None:
            container.profile_service.validator = validator
        response = client.post(
            "/v1/profiles",
            files={"file": ("sample.wav", speech_wav_bytes(3.0), "audio/wav")},
            data={"consent": "true" if consent else "false"},
        )
        return response

    return _add
