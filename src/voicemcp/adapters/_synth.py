"""Small WAV synthesis/analysis helpers shared by fake adapters and tests.

Stdlib only (wave, struct, math) so the fake path runs anywhere, including
CI containers without numpy or torch.
"""

import io
import math
import random
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 16000


def samples_to_wav_bytes(samples: list[float]) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(
            b"".join(struct.pack("<h", max(-32768, min(32767, int(s * 32767)))) for s in samples)
        )
    return buf.getvalue()


def write_wav(path: Path, samples: list[float]) -> None:
    path.write_bytes(samples_to_wav_bytes(samples))


def speech_samples(seconds: float, seed: int = 7) -> list[float]:
    """Word-like tone bursts: enough energy structure for the energy VAD to
    treat as speech, deterministic per seed so tests stay reproducible."""
    rng = random.Random(seed)
    total = int(seconds * SAMPLE_RATE)
    out: list[float] = [0.0] * total
    pos = 0
    while pos < total:
        word_len = int(rng.uniform(0.15, 0.5) * SAMPLE_RATE)
        gap = int(rng.uniform(0.05, 0.25) * SAMPLE_RATE)
        base = rng.uniform(110, 220)
        end = min(pos + word_len, total)
        for i in range(end - pos):
            t = i / SAMPLE_RATE
            freq = base * (1 + 0.08 * math.sin(2 * math.pi * 4.5 * t))
            env = 0.5 + 0.5 * math.sin(math.pi * i / max(1, word_len))
            out[pos + i] = env * (
                0.3 * math.sin(2 * math.pi * freq * t) + 0.04 * (rng.random() - 0.5)
            )
        pos = end + gap
    return out


def silence_samples(seconds: float) -> list[float]:
    n = int(seconds * SAMPLE_RATE)
    noise = random.Random(1)
    # tiny dither so the file is not bit-identical silence everywhere
    return [0.0004 * (noise.random() - 0.5) for _ in range(n)]


def write_speech_wav(path: Path, seconds: float, seed: int = 7) -> None:
    write_wav(path, speech_samples(seconds, seed))


def write_silence_wav(path: Path, seconds: float) -> None:
    write_wav(path, silence_samples(seconds))


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def frame_dbfs(path: Path, frame_s: float = 0.03) -> list[float]:
    """RMS level per frame in dBFS (floored at -120). Assumes 16-bit PCM."""
    with wave.open(str(path), "rb") as w:
        width = w.getsampwidth()
        rate = w.getframerate()
        channels = w.getnchannels()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError(f"expected 16-bit PCM, got sample width {width}")
    step = max(1, int(frame_s * rate))
    n = len(raw) // (2 * channels)
    levels: list[float] = []
    for start in range(0, n, step):
        count = min(step, n - start)
        acc = 0.0
        for i in range(start * channels, (start + count) * channels):
            v = struct.unpack_from("<h", raw, i * 2)[0] / 32768.0
            acc += v * v
        rms = math.sqrt(acc / max(1, count * channels))
        levels.append(max(-120.0, 20 * math.log10(rms) if rms > 0 else -120.0))
    return levels
