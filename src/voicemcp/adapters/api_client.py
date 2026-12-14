"""HTTP client adapter for the VoiceMCP REST API.

The MCP server talks to the same API the web app uses (ADR-0007), so both
frontends behave identically: same validation, same idempotency, same
error envelope. Errors come back as ApiError with the machine code.
"""

import contextlib
import mimetypes
from pathlib import Path
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, code: str, message: str, status: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class VoicemcpApiClient:
    def __init__(self, base_url: str, timeout_s: float = 30.0) -> None:
        self._base = base_url.rstrip("/")
        self._timeout_s = timeout_s

    def upload_profile(self, file_path: Path) -> dict:
        mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        response = self._request(
            "POST",
            f"{self._base}/v1/profiles",
            files={"file": (file_path.name, file_path.read_bytes(), mime)},
            data={"consent": "true"},
        )
        return response

    def submit_clone(self, text: str, idempotency_key: str) -> dict:
        return self._request(
            "POST",
            f"{self._base}/v1/clones",
            json={"text": text},
            headers={"Idempotency-Key": idempotency_key},
        )

    def get_job(self, job_id: str) -> dict:
        return self._request("GET", f"{self._base}/v1/jobs/{job_id}")

    def download_audio(self, audio_url: str, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / Path(audio_url).name
        with (
            httpx.Client(timeout=self._timeout_s) as client,
            client.stream("GET", f"{self._base}{audio_url}") as response,
        ):
            response.raise_for_status()
            with dest.open("wb") as fh:
                for chunk in response.iter_bytes():
                    fh.write(chunk)
        return dest

    def _request(self, method: str, url: str, **kwargs: Any) -> dict:
        try:
            with httpx.Client(timeout=self._timeout_s) as client:
                response = client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(
                "CONNECTION_FAILED",
                f"cannot reach VoiceMCP at {self._base}: {exc}",
                0,
            ) from exc
        if response.status_code >= 400:
            error = {}
            with contextlib.suppress(ValueError):
                error = response.json().get("error", {})
            raise ApiError(
                error.get("code", "HTTP_ERROR"),
                error.get("message", response.text[:200]),
                response.status_code,
            )
        return response.json()
