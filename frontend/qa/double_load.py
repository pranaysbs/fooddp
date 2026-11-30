"""Measure whether /login and /signup render more than once on a phone."""
import json
from playwright.sync_api import sync_playwright

PROBE = """
window.__fs = { formMounts: 0, rootSwaps: 0, shifts: [], loadingScreens: 0, urls: [location.pathname] };
new PerformanceObserver(l => l.getEntries().forEach(e => { if (!e.hadRecentInput) window.__fs.shifts.push(+e.value.toFixed(3)); }))
  .observe({ type: 'layout-shift', buffered: true });
const obs = new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
  if (n.nodeType !== 1) return;
  if (n.matches?.('form') || n.querySelector?.('form')) window.__fs.formMounts++;
  if (m.target.id === 'root') window.__fs.rootSwaps++;
  if ((n.textContent || '').trim() === 'Loading…') window.__fs.loadingScreens++;
})));
document.addEventListener('DOMContentLoaded', () => obs.observe(document.body, { childList: true, subtree: true }));
const push = history.pushState, rep = history.replaceState;
history.pushState = function (...a) { window.__fs.urls.push(String(a[2])); return push.apply(this, a); };
history.replaceState = function (...a) { window.__fs.urls.push('replace:' + String(a[2])); return rep.apply(this, a); };
"""

STALE = {"access_token": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIiwiZXhwIjoxfQ.bad", "organization_id": "1", "role": "owner", "user_id": "1"}

def run(p, label, start, click=None, storage=None):
    b = p.chromium.launch(channel="msedge", headless=True)
    ctx = b.new_context(**p.devices["iPhone 13"] if False else {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True,
                        "device_scale_factor": 3, "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"})
    init = {"foodsavo_cookie_consent": "{\"essential\": true}", **(storage or {})}
    ctx.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(init)})) localStorage.setItem(k,v);")
    ctx.add_init_script(PROBE)
    page = ctx.new_page()
    loads = []
    page.on("load", lambda: loads.append(page.url))
    page.goto(start, wait_until="networkidle")
    if click:
        page.locator(click).first.tap()
        page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    r = page.evaluate("window.__fs")
    print(f"{label:34} full_loads={len(loads)} form_mounts={r['formMounts']} loading_screens={r['loadingScreens']} "
          f"root_swaps={r['rootSwaps']} CLS={sum(r['shifts']):.3f} urls={r['urls']}")
    b.close()

with sync_playwright() as p:
    run(p, "direct /login", "http://localhost:3000/login")
    run(p, "direct /signup", "http://localhost:3000/signup")
    run(p, "landing -> Get Started", "http://localhost:3000/", click="nav button:has-text('Get Started Free')")
    run(p, "direct /login, stale token", "http://localhost:3000/login", storage=STALE)
    run(p, "direct /signup, stale token", "http://localhost:3000/signup", storage=STALE)
