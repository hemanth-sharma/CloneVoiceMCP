import pytest

from voicemcp.adapters.storage.local_fs import LocalAudioStore
from voicemcp.domain.errors import AudioNotFoundError


def test_save_open_roundtrip(tmp_path) -> None:
    store = LocalAudioStore(tmp_path)
    key = store.save(b"RIFFfake", ext="wav")
    assert key.endswith(".wav")
    assert store.open(key).read_bytes() == b"RIFFfake"
    assert store.exists(key) is True


def test_delete_and_missing(tmp_path) -> None:
    store = LocalAudioStore(tmp_path)
    key = store.save(b"x")
    store.delete(key)
    assert store.exists(key) is False
    with pytest.raises(AudioNotFoundError):
        store.open(key)


def test_rejects_path_like_keys(tmp_path) -> None:
    store = LocalAudioStore(tmp_path)
    for bad in ["../secret.wav", "sub/dir/abc.wav", "abc.wav", "", ".", "x" * 33]:
        with pytest.raises(AudioNotFoundError):
            store.open(bad)


def test_no_absolute_escape(tmp_path) -> None:
    store = LocalAudioStore(tmp_path)
    outside = tmp_path.parent / "outside.wav"
    outside.write_bytes(b"nope")
    with pytest.raises(AudioNotFoundError):
        store.open(f"../{outside.name}")


def test_save_is_atomic_no_tmp_leftovers(tmp_path) -> None:
    store = LocalAudioStore(tmp_path)
    store.save(b"data")
    assert list(tmp_path.glob("*.tmp")) == []
