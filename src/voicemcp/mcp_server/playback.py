"""Local audio playback, per-platform, no shell interpolation."""

import shutil
import subprocess
import sys
from pathlib import Path


class PlaybackError(Exception):
    pass


def play_file(path: Path, *, timeout_s: float = 120.0) -> None:
    if sys.platform == "darwin":
        cmd = ["afplay", str(path)]
    elif sys.platform == "win32":
        cmd = [
            "powershell",
            "-c",
            f"(New-Object Media.SoundPlayer '{path}').PlaySync();",
        ]
    else:
        for player in ("paplay", "aplay", "ffplay"):
            if shutil.which(player):
                cmd = (
                    [player, str(path)]
                    if player != "ffplay"
                    else [player, "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)]
                )
                break
        else:
            raise PlaybackError("no audio player found (tried paplay, aplay, ffplay)")
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired as exc:
        raise PlaybackError("playback timed out") from exc
    if proc.returncode != 0:
        stderr = proc.stderr.decode(errors="replace")[-200:]
        raise PlaybackError(f"player exited with {proc.returncode}: {stderr}")
