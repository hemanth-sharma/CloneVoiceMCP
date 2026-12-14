#!/usr/bin/env python3
"""Intelligibility: Whisper transcript of generated audio vs input text.

Word error rate (WER) with a tiny token-level edit distance; no extra
metric libraries. Requires faster-whisper (pip install faster-whisper).

Usage: python benchmarks/wer.py --audio-dir /path/to/clips
"""

import argparse
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def wer(reference: str, hypothesis: str) -> float:
    ref = reference.lower().split()
    hyp = hypothesis.lower().split()
    if not ref:
        return 0.0 if not hyp else 1.0
    # dynamic programming edit distance on word level
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cost = 0 if r == h else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1] / len(ref)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio-dir", required=True)
    parser.add_argument("--texts", required=True, help="json file: {filename: original text}")
    parser.add_argument("--model", default="small")
    args = parser.parse_args()

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("needs faster-whisper: pip install faster-whisper")
        return 1

    import json

    expected = json.loads(Path(args.texts).read_text())
    model = WhisperModel(args.model, device="cpu")
    rates = []
    for filename, reference in sorted(expected.items()):
        path = Path(args.audio_dir) / filename
        if not path.is_file():
            continue
        segments, _ = model.transcribe(str(path), language="en")
        hypothesis = " ".join(s.text for s in segments).strip()
        rate = wer(reference, hypothesis)
        rates.append(rate)
        print(f"{filename:36} wer {rate:.2f}  heard: {hypothesis[:60]}")
    if rates:
        print(f"\nmean WER {statistics.mean(rates):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
