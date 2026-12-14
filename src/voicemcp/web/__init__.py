"""The frontend is served by the API (app.py mounts this directory)."""

from pathlib import Path

WEB_DIR = Path(__file__).parent
assert (WEB_DIR / "index.html").is_file()
