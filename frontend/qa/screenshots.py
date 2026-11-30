"""
Responsive QA: screenshot every page at several viewport widths and report horizontal overflow.

    python qa/screenshots.py [pages...]

Needs: local API on :8000 seeded with scripts/seed_demo.py, frontend build served on :3000,
`pip install playwright` (uses the installed Microsoft Edge, no browser download).
"""
import json
import os
import sys

import httpx
from playwright.sync_api import sync_playwright

APP, API = "http://localhost:3000", "http://localhost:8000"
OUT = os.path.join(os.path.dirname(__file__), "out")
VIEWPORTS = {"phone": (390, 844), "tablet": (820, 1180), "laptop": (1280, 800), "desktop": (1920, 1080)}
PUBLIC = ["/", "/login", "/signup"]
PRIVATE = ["/store", "/hq", "/forecast", "/prep", "/inventory", "/stock", "/purchasing", "/waste", "/roi",
           "/recipes", "/import", "/integrations", "/plans", "/settings", "/admin/payments", "/dashboard",
           "/predictions", "/quick-entry", "/history"]

OVERFLOW_JS = """() => {
  const vw = document.documentElement.clientWidth;
  const over = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    // ignore content inside elements that scroll horizontally on purpose
    let p = el.parentElement, scrolls = false;
    while (p) { const s = getComputedStyle(p).overflowX; if (s === 'auto' || s === 'scroll' || s === 'hidden') { scrolls = true; break; } p = p.parentElement; }
    if (!scrolls && r.right > vw + 1) over.push((el.tagName + '.' + (el.className || '').toString().split(' ').slice(0, 3).join('.')).slice(0, 80) + ' right=' + Math.round(r.right));
  }
  return { docWidth: document.documentElement.scrollWidth, vw, over: over.slice(0, 5) };
}"""


def main(pages):
    os.makedirs(OUT, exist_ok=True)
    tok = httpx.post(f"{API}/auth/login", json={"email": "owner@lonestarburgers.com", "password": "Burgers2026"}).json()
    store = {"access_token": tok["access_token"], "refresh_token": tok["refresh_token"],
             "organization_id": str(tok["organization_id"]), "user_id": str(tok["user_id"]),
             "role": "owner", "onboarding_completed": "true", "foodsavo_cookie_consent": "{\"essential\": true}"}
    report = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        for vp, (w, hgt) in VIEWPORTS.items():
            ctx = browser.new_context(viewport={"width": w, "height": hgt}, device_scale_factor=1)
            ctx.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(store)})) localStorage.setItem(k,v);")
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)[:160]))
            for path in pages:
                errors.clear()
                page.goto(APP + path, wait_until="networkidle")
                page.wait_for_timeout(700)
                name = (path.strip("/").replace("/", "_") or "home") + f"__{vp}.png"
                page.screenshot(path=os.path.join(OUT, name), full_page=path not in ("/",))
                o = page.evaluate(OVERFLOW_JS)
                report[f"{path} @ {vp}"] = {"overflow_px": o["docWidth"] - o["vw"], "offenders": o["over"],
                                            "js_errors": list(errors), "url": page.url.replace(APP, "")}
            ctx.close()
        browser.close()
    bad = {k: v for k, v in report.items() if v["overflow_px"] > 0 or v["offenders"] or v["js_errors"] or v["url"] != k.split(" @ ")[0]}
    print(json.dumps(bad, indent=1) if bad else "no overflow, JS errors or redirects")
    print(f"{len(report)} screenshots in {OUT}")


if __name__ == "__main__":
    main(sys.argv[1:] or PUBLIC + PRIVATE)
