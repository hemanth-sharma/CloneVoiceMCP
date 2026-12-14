"""Upload reading with a hard size cap enforced while streaming."""

from fastapi import UploadFile

from voicemcp.domain.errors import UploadTooLargeError

_CHUNK = 1024 * 1024


async def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    buffer = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise UploadTooLargeError(f"upload exceeds the {max_bytes} byte limit")
    return bytes(buffer)
