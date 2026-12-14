#!/usr/bin/env python3
"""Generate the labeled clip set for validation tests and benchmarks.

Clips land in tests/fixtures/audio/ (gitignored - regenerate locally or
in CI with: python tests/fixtures/gen_fixtures.py). Needs ffmpeg and,
for real speech, espeak.

Labels (filename prefix):
  one_speaker_*  -> accept
  two_speakers_* -> MULTIPLE_SPEAKERS (needs resemblyzer to actually catch)
  silence_*      -> NO_SPEECH
  noise_*        -> usually NO_SPEECH; broadband noise can trick the
                    energy VAD - a known, documented weakness
"""

import shutil
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).parent / "audio"

TEXT_A = (
    "The quick brown fox jumps over the lazy dog while the rain keeps "
    "falling softly on the empty street outside my window."
)
TEXT_B = (
    "She sells seashells by the seashore and the bells keep ringing "
    "through the quiet hills in the early morning fog."
)


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def espeak_wav(text: str, out: Path, voice: str = "en") -> None:
    run(["espeak", "-v", voice, "-s", "150", "-w", str(out), text])


def mix(a: Path, b: Path, out: Path) -> None:
    run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(a),
            "-i",
            str(b),
            "-filter_complex",
            "amix=inputs=2:duration=longest",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(out),
        ]
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    have_espeak = shutil.which("espeak") is not None
    have_ffmpeg = shutil.which("ffmpeg") is not None
    if not have_ffmpeg:
        print("ffmpeg missing; cannot build the clip set", file=sys.stderr)
        return 1

    if have_espeak:
        a = OUT / "_tmp_a.wav"
        b = OUT / "_tmp_b.wav"
        espeak_wav(TEXT_A, a, voice="en-us")
        espeak_wav(TEXT_B, b, voice="en+f2")
        shutil.copyfile(a, OUT / "one_speaker_espeak.wav")
        mix(a, b, OUT / "two_speakers_espeak.wav")
        a.unlink(missing_ok=True)
        b.unlink(missing_ok=True)
    else:
        print("espeak missing; skipping real-speech clips", file=sys.stderr)

    run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono",
            "-t",
            "6",
            str(OUT / "silence_6s.wav"),
        ]
    )
    run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anoisesrc=r=16000:d=6:c=pink:a=0.3",
            "-ac",
            "1",
            str(OUT / "noise_6s.wav"),
        ]
    )
    print(f"clips in {OUT}:")
    for clip in sorted(OUT.glob("*.wav")):
        print(" ", clip.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
