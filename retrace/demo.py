"""Talk to the demo sites' control API: fresh data, page changes, and the real outcome."""
import threading
import time

import httpx
import uvicorn

from .config import DEMO_PORT, DEMO_URL
from .engine import create_run, execute
from . import db


def up():
    try:
        return httpx.get(DEMO_URL, timeout=1).status_code == 200
    except httpx.HTTPError:
        return False


def start_sites():
    """Serve the demo sites from a background thread unless they are already running."""
    if up():
        return
    from demo_sites.app import app
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=DEMO_PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if up():
            return
        time.sleep(0.05)
    raise RuntimeError(f"The demo sites did not start on port {DEMO_PORT}")


def new_world(changes=()):
    return httpx.post(f"{DEMO_URL}/_control/worlds", json={"changes": list(changes)}).raise_for_status().json()["id"]


def world_state(world):
    return httpx.get(f"{DEMO_URL}/_control/worlds/{world}").raise_for_status().json()


def run_task(task, inputs, changes=(), mode="auto", run_id=None, **kw):
    """Run a built-in task on fresh data, then check the outcome independently of the agent."""
    world = new_world(changes)
    run_id = run_id or create_run(task.template, inputs, task.start_url, mode, changes)
    row = execute(task.template, inputs, task.start_url, mode=mode, run_id=run_id,
                  open_url=f"{task.start_url}?world={world}", **kw)
    verdict = "correct" if task.check(world_state(world), inputs, row["output"]) else "wrong"
    db.update("runs", run_id, verdict=verdict)
    return {**row, "verdict": verdict}
