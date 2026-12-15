"""Retake the landing page's pictures from the demo sites: python -m retrace.web.make_shots"""
from pathlib import Path

from playwright.sync_api import sync_playwright

from .. import demo
from ..config import DEMO_URL

OUT = Path(__file__).parent / "static" / "shots"
demo.start_sites()
with sync_playwright() as p:
    browser = p.chromium.launch()
    for change, path in (("rename", "/shop/product/1"), ("move", "/invoices/INV-1005"), ("add", "/shop")):
        for name, changes in ((f"{change}-before", []), (change, [change])):
            page = browser.new_page(viewport={"width": 1200, "height": 800})
            page.goto(f"{DEMO_URL}{path}?world={demo.new_world(changes)}")
            page.screenshot(path=OUT / f"{name}.jpg", type="jpeg", quality=82)
    browser.close()
