"""Screenshot only the landing-page metrics section at phone and desktop widths."""
import os
from playwright.sync_api import sync_playwright

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for name, (w, h) in {"phone": (390, 844), "desktop": (1440, 900)}.items():
        page = b.new_page(viewport={"width": w, "height": h})
        page.goto("http://localhost:3000/", wait_until="networkidle", timeout=60000)
        el = page.locator("#metrics")
        el.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        el.screenshot(path=os.path.join(OUT, f"metrics__{name}.png"))
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        print(name, "saved; horizontal overflow px:", overflow)
        page.close()
    b.close()
