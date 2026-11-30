"""On a throttled phone connection, does /login or /signup change on screen after first paint?"""
import io
from playwright.sync_api import sync_playwright
from PIL import Image, ImageChops

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for path in ("/login", "/signup"):
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        ctx.add_init_script("localStorage.setItem('foodsavo_cookie_consent', JSON.stringify({essential:true}));")
        page = ctx.new_page()
        cdp = ctx.new_cdp_session(page)
        cdp.send("Network.enable")
        cdp.send("Network.setCacheDisabled", {"cacheDisabled": True})
        cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 150,
                                                       "downloadThroughput": 1.6e6 / 8, "uploadThroughput": 750e3 / 8})
        page.goto("http://localhost:3000" + path, wait_until="commit", timeout=120000)
        page.wait_for_selector("form", timeout=60000)          # first paint of the form
        page.wait_for_timeout(50)
        first = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
        page.wait_for_timeout(2500)
        later = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
        diff = ImageChops.difference(first, later).convert("L").point(lambda v: 255 if v > 24 else 0)
        changed = sum(diff.histogram()[255:]) / (first.width * first.height) * 100
        box = diff.getbbox()
        print(f"{path:8} pixels changed after first paint: {changed:.2f}%  region: {box}")
        ctx.close()
    b.close()
