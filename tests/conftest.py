"""Tests use their own port, data folder and the stub, and never touch saved scripts or a real key."""
import os
import socket
import tempfile

with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    os.environ["RETRACE_DEMO_PORT"] = str(s.getsockname()[1])
os.environ["RETRACE_DATA"] = tempfile.mkdtemp(prefix="retrace-test-")
os.environ["RETRACE_RESULTS"] = tempfile.mkdtemp(prefix="retrace-results-")

import pytest  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from retrace import config, db, demo, engine  # noqa: E402

engine.FIND_SECONDS = 0.4  # the demo sites render at once, so a long wait for a missing element only slows tests

for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "RETRACE_PROVIDER", "RETRACE_MAX_SPEND_USD", "RETRACE_MODEL"):
    os.environ.pop(name, None)


@pytest.fixture(scope="session", autouse=True)
def sites():
    db.init()
    demo.start_sites()
    return config.DEMO_URL


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()
