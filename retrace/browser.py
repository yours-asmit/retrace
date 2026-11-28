"""Thin layer over Playwright: read the page, find an element, act on it."""
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError

JS = (Path(__file__).parent / "page.js").read_text()
ACTIONS = ("click", "fill", "select", "check", "press", "read")


class ActionError(Exception):
    """The browser could not do what was asked."""


class Browser:
    def __init__(self, page, shots_dir=None, downloads_dir=None):
        self.page, self.shots_dir, self.downloads_dir = page, shots_dir, downloads_dir
        self.shots, self.shot_seconds, self.downloads = 0, 0.0, []
        page.set_default_timeout(5000)
        page.on("download", lambda d: self.downloads.append(d))

    def open(self, url):
        try:
            self.page.goto(url, wait_until="load", timeout=20000)
        except PlaywrightError as e:
            raise ActionError(f"Could not open {url}: {first_line(e)}") from e
        self.origin = urlsplit(self.page.url)[:2]

    def js(self, expr, arg=None, handle=False):
        """Run a page helper, re-injecting it and retrying once if the page just navigated."""
        for attempt in range(3):
            try:
                if not self.page.evaluate("() => !!window.__rt"):
                    self.page.evaluate(JS)
                return (self.page.evaluate_handle if handle else self.page.evaluate)(expr, arg)
            except PlaywrightError as e:
                if attempt == 2 or not re.search("context was destroyed|navigat|__rt", str(e)):
                    raise ActionError(first_line(e)) from e
                self.page.wait_for_load_state("load")

    def state(self):
        return self.js("() => window.__rt.state()")

    def snapshot(self, limit=250):
        snap = self.js("limit => window.__rt.snapshot(limit)", limit)
        return {**self.state(), **snap}

    def by_ref(self, ref):
        if not re.fullmatch(r"e\d+", ref or ""):
            raise ActionError(f"'{ref}' is not an element on this page")
        handle = self.js("i => window.__retrace?.refs[i] ?? null", int(ref[1:]), handle=True).as_element()
        if not handle:
            raise ActionError(f"{ref} is no longer on the page")
        return handle

    def describe(self, handle):
        return self.js("el => window.__rt.describe(el)", handle)

    def resolve(self, targets):
        """Try each known description of the element, newest first."""
        for target in targets:
            found = self.js("d => window.__rt.resolve(d)", target, handle=True)
            handle = found.get_property("el").as_element()
            if handle:
                return handle, found.get_property("strategy").json_value()
        return None, None

    def act(self, action, handle, value=""):
        """Perform one action. Returns text for `read`, otherwise None."""
        self.shoot(handle)
        try:
            if action == "click":
                handle.click(timeout=2500)
            elif action == "fill":
                handle.fill(value, timeout=2500)
                if handle.input_value() != value:
                    raise ActionError(f"The field did not accept '{value}'")
            elif action == "select":
                handle.select_option(label=value, timeout=2500)
            elif action == "check":
                handle.set_checked(value.lower() not in ("false", "no", "off"), timeout=2500)
            elif action == "press":
                handle.press(value or "Enter", timeout=2500)
            elif action == "read":
                return " ".join(handle.inner_text().split())
            else:
                raise ActionError(f"Unknown action '{action}'")
            self.page.wait_for_load_state("load", timeout=10000)
        except PlaywrightError as e:
            raise ActionError(f"Could not {action}: {first_line(e)}") from e
        if urlsplit(self.page.url)[:2] != self.origin:
            raise ActionError(f"The page left the starting site for {urlsplit(self.page.url).netloc}")

    def shoot(self, handle=None):
        if not self.shots_dir:
            return
        start = time.perf_counter()
        self.shots += 1
        try:
            if handle:
                handle.scroll_into_view_if_needed(timeout=1000)
                self.js("el => window.__rt.mark(el)", handle)
            self.page.screenshot(path=self.shots_dir / f"{self.shots}.jpg", type="jpeg", quality=70)
            self.js("() => window.__rt.unmark()")
        except (PlaywrightError, ActionError):
            pass  # a missing picture must never fail a run
        self.shot_seconds += time.perf_counter() - start

    def save_downloads(self):
        """Wait for downloads to finish, and keep them if there is somewhere to put them."""
        names = []
        for d in self.downloads:
            name = Path(d.suggested_filename).name
            if self.downloads_dir:
                self.downloads_dir.mkdir(parents=True, exist_ok=True)
                d.save_as(self.downloads_dir / name)
            else:
                d.failure()
            names.append(name)
        return names


def first_line(error):
    return str(error).strip().splitlines()[0][:200]
