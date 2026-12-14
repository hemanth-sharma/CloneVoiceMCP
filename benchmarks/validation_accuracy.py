#!/usr/bin/env python3
"""Validation accuracy over the labeled clip set.

Runs the auto validator (energy VAD path when torch is absent, silero
when installed) against tests/fixtures/audio and prints a per-clip table
plus a speech-presence confusion matrix. Speaker-level accuracy is only
meaningful with resemblyzer installed.

Usage: python benchmarks/validation_accuracy.py
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

FIXTURES = ROOT / "tests/fixtures/audio"
LABEL_NEGATIVE = ("silence", "noise")


def ensure_clips() -> None:
    if len(list(FIXTURES.glob("*.wav"))) < 3:
        print("generating labeled clips...")
        subprocess.run(
            [sys.executable, str(ROOT / "tests/fixtures/gen_fixtures.py")],
            check=True,
        )


def build_validator():
    from voicemcp.bootstrap import build_auto_validator
    from voicemcp.config import Settings

    settings = Settings()
    try:
        composite = build_auto_validator(settings)
        print("validator: auto (silero/resemblyzer when available)")
        return composite
    except Exception:
        pass
    checks = []
    from voicemcp.adapters.validation.composite import DurationCheck
    from voicemcp.adapters.validation.energy_vad import EnergySpeechPresenceCheck

    checks.append(DurationCheck(settings.min_sample_seconds))
    checks.append(
        EnergySpeechPresenceCheck(
            min_speech_seconds=settings.min_speech_seconds,
            speech_ratio_threshold=settings.speech_ratio_threshold,
            speech_dbfs_threshold=settings.speech_dbfs_threshold,
        )
    )
    print("validator: energy VAD baseline")
    from voicemcp.adapters.validation.composite import CompositeValidator

    return CompositeValidator(checks)


def main() -> int:
    ensure_clips()
    validator = build_validator()

    tp = fp = tn = fn = 0
    print(f"\n{'clip':36} {'label':8} {'decision':8} code")
    for clip in sorted(FIXTURES.glob("*.wav")):
        name = clip.name
        # two-speaker clips contain speech; only the SPEAKER check should
        # reject them, so at the speech-presence level they are positive
        expected_positive = name.startswith(("one_speaker", "two_speakers"))

        result = validator.validate(clip)
        accepted = result.ok
        mark = "ok" if accepted == expected_positive else "MISS"
        if expected_positive and accepted:
            tp += 1
        elif expected_positive and not accepted:
            fn += 1
        elif not expected_positive and accepted:
            fp += 1
        else:
            tn += 1
        code = result.code.value if result.code else "-"
        label = "accept" if expected_positive else "reject"
        print(f"{name:36} {label:8} {('accept' if accepted else 'reject'):8} {code} {mark}")

    total = tp + fp + tn + fn
    accuracy = (tp + tn) / total if total else 0.0
    print("\nspeech-presence confusion matrix")
    print(f"  true positives  (accept, labeled accept): {tp}")
    print(f"  false negatives (reject, labeled accept): {fn}")
    print(f"  true negatives  (reject, labeled reject): {tn}")
    print(f"  false positives (accept, labeled reject): {fp}")
    print(f"  accuracy: {accuracy:.2f} of {total} clips")
    if fp:
        print(
            "\nknown weakness: broadband noise can pass the energy VAD; "
            "silero (the [vad] extra) closes most of this gap"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
