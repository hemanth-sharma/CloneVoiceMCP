#!/usr/bin/env python3
"""Real-time factor: generation time / audio duration, per text length.

Works with any configured engine. The fake engine reports RTF ~0 - the
point is to have the harness ready and measured before a real model is
installed, not to pretend fake numbers mean anything for production.

Usage:
  python benchmarks/rtf.py --engine fake
  python benchmarks/rtf.py --engine chatterbox   # needs the [tts] extra
"""

import argparse
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

TEXTS = {
    "short (40 chars)": "Hello, this is a short voice clone test.",
    "medium (220 chars)": (
        "This paragraph stands in for a medium sized request, roughly the "
        "length of a spoken paragraph with several sentences and a little "
        "variety in the phrasing so the synthesis has some work to do."
    ),
    "long (900 chars)": (
        "A longer request looks like this. It repeats the same ideas a few "
        "times to reach several hundred characters, the way a long message "
        "would. The engine has to hold the voice steady across many "
        "sentences. Pauses appear between sentences. The pacing stays "
        "similar. This block exists so the benchmark can measure how real "
        "time factor drifts with length, if it drifts at all. More text "
        "means more audio and proportionally more compute for most models. "
        "That is the whole point of the long case. Nothing else changes "
        "between the runs, the same sample and the same settings are used."
    ),
}

RUNS = 3


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", default="fake")
    args = parser.parse_args()

    from voicemcp.adapters._synth import write_speech_wav
    from voicemcp.bootstrap import build_engine

    try:
        engine = build_engine(args.engine)
    except ValueError as exc:
        print(exc)
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        sample = Path(tmp) / "sample.wav"
        write_speech_wav(sample, 5.0)
        print(f"engine: {engine.name}\n")
        print(f"{'case':20} {'runs':6} {'audio_s':8} {'gen_s':8} {'rtf':8}")
        for label, text in TEXTS.items():
            gen_times = []
            audio_s = 0.0
            for _ in range(RUNS):
                start = time.perf_counter()
                clip = engine.synthesize(text, sample)
                gen_times.append(time.perf_counter() - start)
                audio_s = clip.duration_s
            rtf = statistics.mean(gen_times) / max(audio_s, 0.001)
            print(
                f"{label:20} {RUNS:<6} {audio_s:<8.2f} "
                f"{statistics.mean(gen_times):<8.3f} {rtf:<8.3f}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
