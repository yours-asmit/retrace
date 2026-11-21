"""Paths, ports and settings. Values in a git-ignored .env file fill in unset variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path=ROOT / ".env"):
    if path.exists():
        for line in path.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#") and value.strip():
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env()
DATA = Path(os.environ.get("RETRACE_DATA", ROOT / "data"))
RESULTS = Path(os.environ.get("RETRACE_RESULTS", ROOT / "results"))
APP_PORT = int(os.environ.get("RETRACE_PORT", 8100))
DEMO_PORT = int(os.environ.get("RETRACE_DEMO_PORT", 8110))
DEMO_URL = f"http://127.0.0.1:{DEMO_PORT}"
# Public mode serves strangers from one address. See web/public.py for what it changes.
PUBLIC = os.environ.get("RETRACE_PUBLIC") == "1"
PUBLIC_HOSTS = [h.strip() for h in (os.environ.get("RETRACE_HOSTS") or os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "").split(",") if h.strip()]
SLOTS = int(os.environ.get("RETRACE_SLOTS", 3))  # browsers open at once
