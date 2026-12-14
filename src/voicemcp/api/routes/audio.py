"""Audio download/stream endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from voicemcp.api.deps import Container, get_container

router = APIRouter(prefix="/v1", tags=["audio"])

ContainerDep = Annotated[Container, Depends(get_container)]

_CONTENT_TYPES = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "flac": "audio/flac",
    "m4a": "audio/mp4",
    "webm": "audio/webm",
}


@router.get("/audio/{audio_id}")
def get_audio(
    audio_id: str,
    container: ContainerDep,
    download: bool = False,
) -> FileResponse:
    # AudioNotFoundError maps to a 404 envelope via the error handlers
    path = container.playback.open_clip(audio_id)
    media_type = _CONTENT_TYPES.get(path.suffix.lstrip(".").lower(), "application/octet-stream")
    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{path.name}"'
    return FileResponse(path, media_type=media_type, headers=headers)
