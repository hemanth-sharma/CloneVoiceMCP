#!/usr/bin/env python3
"""Voice similarity: Resemblyzer cosine between the sample and each output.

Also compares against a different speaker as a baseline, so the number
has meaning. Requires the [speaker] extra.

Usage: python benchmarks/similarity.py --output-dir /path/to/generated
"""

import argparse
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def load_wav_16k_mono(path: Path):
    from resemblyzer import preprocess_wav

    return preprocess_wav(str(path))


def wav_is_16k_mono(path: Path) -> bool:
    with wave.open(str(path), "rb") as w:
        return w.getframerate() == 16000 and w.getnchannels() == 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", required=True, help="the original sample wav")
    parser.add_argument("--other-speaker", required=True, help="a different person clip (baseline)")
    parser.add_argument("--outputs", required=True, help="directory of generated clips")
    args = parser.parse_args()

    try:
        import numpy as np
        from resemblyzer import VoiceEncoder
    except ImportError:
        print("needs the [speaker] extra: pip install '.[speaker]'")
        return 1

    encoder = VoiceEncoder()
    sample = load_wav_16k_mono(Path(args.sample))
    other = load_wav_16k_mono(Path(args.other_speaker))
    sample_emb = encoder.embed_utterance(sample)
    other_emb = encoder.embed_utterance(other)

    def cos(a, b):
        return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

    print(f"{'clip':40} similarity")
    print(f"{'[baseline] different speaker':40} {cos(sample_emb, other_emb):.3f}")
    out_dir = Path(args.outputs)
    scores = []
    for clip in sorted(out_dir.glob("*.wav")):
        if not wav_is_16k_mono(clip):
            print(f"{clip.name:40} skipped (not 16k mono)")
            continue
        emb = encoder.embed_utterance(load_wav_16k_mono(clip))
        score = cos(sample_emb, emb)
        scores.append(score)
        print(f"{clip.name:40} {score:.3f}")
    if scores:
        scores.sort()
        mid = len(scores) // 2
        p50 = scores[mid]
        p95 = scores[min(len(scores) - 1, int(0.95 * (len(scores) - 1)))]
        print(f"\np50 {p50:.3f}  p95 {p95:.3f}")
        print(
            "report alongside the different-speaker baseline - a clone should sit clearly above it"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
