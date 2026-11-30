"""On a throttled 'fast 3G' phone connection, record when each visual change happens on /login and /signup."""
import json
import sys
from playwright.sync_api import sync_playwright

TIMELINE = """
window.__t = [];
const t0 = performance.now(), mark = (k) => window.__t.push([k, Math.round(performance.now() - t0)]);
document.fonts.addEventListener('loadingdone', () => mark('webfont swapped in'));
new MutationObserver(() => {
  const root = document.getElementById('root');
  const txt = root ? root.innerText.trim().slice(0, 30).replace(/\\s+/g, ' ') : '';
  if (txt !== window.__last) { window.__last = txt; mark('root shows: ' + (txt || '(empty)')); }
}).observe(document, { childList: true, subtree: true, characterData: true });
new PerformanceObserver(l => l.getEntries().forEach(e => mark('resource ' + e.name.split('/').pop().split('?')[0].slice(0, 40))))
  .observe({ type: 'resource' });
"""

stale = len(sys.argv) > 1 and sys.argv[1] == "stale"
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for path in ("/login", "/signup"):
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        store = {"foodsavo_cookie_consent": "{\"essential\": true}"}
        if stale:
            store.update(access_token="eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIiwiZXhwIjoxfQ.bad", organization_id="1", role="owner", user_id="1")
        ctx.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(store)})) localStorage.setItem(k,v);")
        ctx.add_init_script(TIMELINE)
        page = ctx.new_page()
        cdp = ctx.new_cdp_session(page)
        cdp.send("Network.enable")
        cdp.send("Network.setCacheDisabled", {"cacheDisabled": True})
        cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 150,
                                                       "downloadThroughput": 1.6e6 / 8, "uploadThroughput": 750e3 / 8})
        page.goto("http://localhost:3000" + path, wait_until="load", timeout=120000)
        page.wait_for_timeout(4000)
        print(f"--- {path}{' (stale token)' if stale else ''}")
        for k, ms in page.evaluate("window.__t"):
            if k.startswith("resource") and not any(x in k for x in ("woff", "css2", "svg", "png", ".js", ".css", "me")):
                continue
            print(f"{ms:6} ms  {k}")
        ctx.close()
    b.close()
