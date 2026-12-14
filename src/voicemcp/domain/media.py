"""Content sniffing by magic bytes - never trust the file name.

Pure byte classification, so it lives in the domain where both services
and adapters can use it without breaking the dependency direction.
"""

from voicemcp.domain.models import MediaKind

_BRAND_TO_KIND = {
    b"M4A ": MediaKind.M4A,
    b"M4B ": MediaKind.M4A,
    b"qt  ": MediaKind.MP4,
}

SUPPORTED_KINDS = frozenset(MediaKind)


def sniff_media_kind(data: bytes) -> MediaKind | None:
    if len(data) < 12:
        return None
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return MediaKind.WAV
    if data[:4] == b"fLaC":
        return MediaKind.FLAC
    if data[:4] == b"OggS":
        return MediaKind.OGG
    if data[:4] == b"\x1aE\xdf\xa3":  # EBML: webm / mkv
        return MediaKind.WEBM
    if data[4:8] == b"ftyp":
        brand = data[8:12]
        return _BRAND_TO_KIND.get(brand, MediaKind.MP4)
    if data[:3] == b"ID3":
        return MediaKind.MP3
    # raw MPEG audio frame sync (11 set bits)
    if data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        return MediaKind.MP3
    return None
