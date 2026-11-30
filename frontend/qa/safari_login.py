"""Reproduce 'login reloads twice' in WebKit with an iPhone profile. Read-only: loads pages, never submits.

    python qa/safari_login.py [base_url]
"""
import sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://foodsavo.com"

PROBE = """
window.__fs = { mounts: 0, urls: [location.href.replace(location.origin, '')] };
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
  if (n.nodeType === 1 && (n.matches?.('form') || n.querySelector?.('form'))) window.__fs.mounts++;
}))).observe(document, { childList: true, subtree: true });
const push = history.pushState, rep = history.replaceState;
history.pushState = function (...a) { window.__fs.urls.push('push ' + a[2]); return push.apply(this, a); };
history.replaceState = function (...a) { window.__fs.urls.push('replace ' + a[2]); return rep.apply(this, a); };
"""


def scenario(p, label, actions, storage=None):
    iphone = p.devices["iPhone 13"]
    b = p.webkit.launch()
    ctx = b.new_context(**iphone)
    init = {"foodsavo_cookie_consent": '{"essential":true}', **(storage or {})}
    ctx.add_init_script("for (const [k,v] of Object.entries(%s)) localStorage.setItem(k,v);" % __import__("json").dumps(init))
    ctx.add_init_script(PROBE)
    page = ctx.new_page()
    docs, errors, console = [], [], []
    page.on("framenavigated", lambda f: f == page.main_frame and docs.append(f.url.replace(BASE, "")))
    page.on("request", lambda r: r.resource_type == "document" and docs.append("DOC " + r.url.replace(BASE, "")))
    page.on("pageerror", lambda e: errors.append(str(e)[:150]))
    page.on("console", lambda m: m.type in ("error", "warning") and console.append(m.text[:150]))
    actions(page)
    page.wait_for_timeout(3000)
    st = page.evaluate("window.__fs")
    doc_loads = [d for d in docs if d.startswith("DOC ")]
    print(f"\n== {label}")
    print(f"   document requests: {len(doc_loads)} {doc_loads}")
    print(f"   form mounts in last document: {st['mounts']}   history: {st['urls']}")
    print(f"   final url: {page.url.replace(BASE, '')}")
    if errors:
        print(f"   JS errors: {errors}")
    if console:
        print(f"   console: {console[:4]}")
    b.close()


with sync_playwright() as p:
    scenario(p, "open /login directly", lambda pg: pg.goto(BASE + "/login", wait_until="load"))
    scenario(p, "landing -> tap Sign In (menu on phone)", lambda pg: (
        pg.goto(BASE + "/", wait_until="load"), pg.wait_for_timeout(1500),
        pg.locator("nav button[aria-label='Toggle menu']").tap(), pg.wait_for_timeout(400),
        pg.locator("nav button", has_text="Sign In").last.tap()))
    scenario(p, "open /login with an expired saved session", lambda pg: pg.goto(BASE + "/login", wait_until="load"),
             storage={"access_token": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIiwiZXhwIjoxfQ.x", "refresh_token": "stale",
                      "organization_id": "1", "role": "owner", "user_id": "1"})
    scenario(p, "open /dashboard signed out (redirect to login)", lambda pg: pg.goto(BASE + "/dashboard", wait_until="load"))
    scenario(p, "wrong password on /login", lambda pg: (
        pg.goto(BASE + "/login", wait_until="load"), pg.wait_for_timeout(1000),
        pg.fill("input[type=email]", "nobody-qa@example.com"), pg.fill("input[type=password]", "WrongPass123"),
        pg.locator("form button[type=submit]").tap()))
