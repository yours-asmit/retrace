"""Public mode (RETRACE_PUBLIC=1): what changes when strangers can reach the app.

Each visitor gets a private data folder and a private copy of the demo sites. Runs are
queued and limited, tasks can't point at other websites, and the demo sites' control API
is never routed. Visitor data is deleted after a day.
"""
import os
import re
import secrets
import shutil
import threading
import time
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qsl, urlencode

from starlette.responses import PlainTextResponse

from .. import config, db

COOKIE = "retrace_visitor"
MAX_AGE = 24 * 3600
MAX_VISITORS = 400
MAX_BODY = 16_384
RUNS_PER_HOUR = 40
QUEUE = 6  # runs going or waiting, over all visitors
SITES = re.compile(r"/(shop|invoices|crm|static/products)(/.*)?|/static/sites\.css|/demo/?")

_lock = threading.Lock()
_active, _history = set(), {}


def folder(visitor):
    return config.DATA / "visitors" / visitor


def prune(now=None):
    """Delete visitors idle for a day, then the oldest ones above the limit."""
    root, now = config.DATA / "visitors", now or time.time()
    if not root.exists():
        return
    found = sorted((p for p in root.iterdir() if p.name not in _active), key=lambda p: p.stat().st_mtime)
    for i, p in enumerate(found):
        if now - p.stat().st_mtime > MAX_AGE or len(found) - i > MAX_VISITORS:
            shutil.rmtree(p, ignore_errors=True)
    with _lock:
        for v in [v for v, times in _history.items() if now - times[-1] > 3600]:
            del _history[v]


def prune_hourly():
    def loop():
        while True:
            prune()
            time.sleep(3600)
    threading.Thread(target=loop, daemon=True).start()


def claim(visitor):
    """Reserve a place for one run. Returns a message for the visitor if there isn't one."""
    now = time.time()
    with _lock:
        recent = [t for t in _history.get(visitor, []) if now - t < 3600]
        if visitor in _active:
            return "Your last run is still going. Try again when it finishes."
        if len(recent) >= RUNS_PER_HOUR:
            return f"This demo allows {RUNS_PER_HOUR} runs an hour. Try again later."
        if len(_active) >= QUEUE:
            return "The demo is busy. Try again in a minute."
        _active.add(visitor)
        _history[visitor] = [*recent, now]
    os.utime(folder(visitor))


def release(visitor):
    with _lock:
        _active.discard(visitor)


class PublicApp:
    """Sits in front of the app and the demo sites, and decides who is asking."""

    def __init__(self, app, sites):
        self.app, self.sites = app, sites

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        if scope["method"] not in ("GET", "HEAD"):
            size = headers.get(b"content-length", b"")
            if scope["method"] != "DELETE" and (not size.isdigit() or int(size) > MAX_BODY):
                return await PlainTextResponse("Request too large", 413)(scope, receive, send)
        path, site = scope["path"], SITES.fullmatch(scope["path"])
        if not site and not path.startswith(("/app", "/api/", "/files/")):
            return await self.app(scope, receive, send)

        visitor, new = self.visitor(headers), False
        if not visitor:
            visitor, new = secrets.token_urlsafe(18), True
        scope = {**scope, "state": {**scope.get("state", {}), "visitor": visitor}}

        async def reply(message):
            if new and message["type"] == "http.response.start":
                cookie = f"{COOKIE}={visitor}; Path=/; Max-Age={MAX_AGE}; HttpOnly; Secure; SameSite=Lax"
                message = {**message, "headers": [*message["headers"], (b"set-cookie", cookie.encode())]}
            await send(message)

        if site:
            return await self.sites(self.own_world(scope, visitor), receive, reply)
        home = folder(visitor)
        if not (home / "retrace.db").exists():
            prune()
            db.init(home)
        token = db.folder.set(home)
        try:
            await self.app(scope, receive, reply)
        finally:
            db.folder.reset(token)

    @staticmethod
    def visitor(headers):
        try:
            jar = SimpleCookie(headers.get(b"cookie", b"").decode("latin-1"))
        except CookieError:
            return None
        value = jar[COOKIE].value if COOKIE in jar else ""
        return value if re.fullmatch(r"[\w-]{24}", value) else None

    def own_world(self, scope, visitor):
        """Show this visitor their own copy of the sites, whatever world the request names."""
        from demo_sites.app import make_world, worlds
        world = f"visitor-{visitor}"
        if world not in worlds:
            make_world(world_id=world)
        query = [(k, v) for k, v in parse_qsl(scope["query_string"].decode("latin-1")) if k != "world"]
        headers = [(k, v) for k, v in scope["headers"] if k != b"cookie"] + [(b"cookie", f"retrace_world={world}".encode())]
        path = "/" if scope["path"].rstrip("/") == "/demo" else scope["path"]
        return {**scope, "path": path, "raw_path": path.encode(), "query_string": urlencode(query).encode(), "headers": headers}
