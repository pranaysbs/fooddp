"""WebKit iPhone: sign up, sign out, then sign in for real. Records every full page load, route change,
full-screen spinner and how many times the visible page content is replaced.

    python qa/safari_signin.py <frontend_url> <api_url> <label>
"""
import json
import sys
import time

import httpx
from playwright.sync_api import sync_playwright

APP, API, LABEL = sys.argv[1], sys.argv[2], sys.argv[3]
EMAIL, PW = f"iphone-qa-{int(time.time())}@example.com", "IphoneQa2026"

# Create an account with a location through the API, like a returning customer
s = httpx.post(f"{API}/auth/signup", json={"email": EMAIL, "password": PW, "full_name": "Iphone Tester",
                                          "business_name": "Safari Grill", "business_type": "other"}).json()
h = {"Authorization": f"Bearer {s['access_token']}"}
httpx.post(f"{API}/organizations/{s['organization_id']}/locations", json={"name": "Main", "timezone": "America/Chicago"}, headers=h)

PROBE = """
window.__fs = { views: [], spinners: 0, urls: [location.pathname] };
let last = '';
const snap = () => {
  const root = document.getElementById('root'); if (!root) return;
  const t = root.innerText.trim().replace(/\\s+/g, ' ').slice(0, 40);
  if (t && t !== last) { last = t; window.__fs.views.push(location.pathname + ' | ' + t); }
  if (root.querySelector('[aria-label="Loading"]') || /^Loading/.test(t)) window.__fs.spinners++;
};
new MutationObserver(snap).observe(document, { childList: true, subtree: true, characterData: true });
for (const k of ['pushState', 'replaceState']) { const o = history[k]; history[k] = function (...a) { window.__fs.urls.push(k + ' ' + a[2]); return o.apply(this, a); }; }
"""

with sync_playwright() as p:
    b = p.webkit.launch()
    ctx = b.new_context(**p.devices["iPhone 13"])
    ctx.add_init_script("localStorage.setItem('foodsavo_cookie_consent', JSON.stringify({essential:true}));")
    ctx.add_init_script(PROBE)
    page = ctx.new_page()
    docs, api_calls, errors = [], [], []
    page.on("request", lambda r: r.resource_type == "document" and docs.append(r.url.replace(APP, "")))
    page.on("response", lambda r: r.url.startswith(API) and api_calls.append(f"{r.status} {r.request.method} {r.url.replace(API, '')}"))
    page.on("pageerror", lambda e: errors.append(str(e)[:150]))

    page.goto(APP + "/login", wait_until="load")
    page.wait_for_timeout(1500)
    page.fill("input[type=email]", EMAIL)
    page.fill("input[type=password]", PW)
    page.locator("form button[type=submit]").tap()
    page.wait_for_timeout(6000)
    st = page.evaluate("window.__fs")
    print(f"\n===== {LABEL}")
    print(f"full page loads: {len(docs)} {docs}")
    print(f"route changes:   {st['urls']}")
    print(f"spinner frames:  {st['spinners']}")
    print("screens shown, in order:")
    for v in st["views"]:
        print("   ", v)
    print(f"final url: {page.url.replace(APP, '')}")
    print("api calls:", api_calls)
    if errors:
        print("JS errors:", errors)
    b.close()
