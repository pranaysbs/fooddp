"""Check both navbars (landing + app) at phone/tablet/desktop widths, menu closed and open."""
import json
import os

import httpx
from playwright.sync_api import sync_playwright

OUT = os.path.join(os.path.dirname(__file__), "out", "nav")
os.makedirs(OUT, exist_ok=True)
WIDTHS = [390, 768, 820, 1024, 1180, 1280, 1440]

CHECK = """() => {
  const nav = document.querySelector('nav');
  const r = nav.getBoundingClientRect();
  const vw = document.documentElement.clientWidth;
  const bar = nav.firstElementChild;
  const visible = [...bar.querySelectorAll('a, button')].filter(e => e.offsetParent !== null);
  const tops = new Set(visible.map(e => Math.round(e.getBoundingClientRect().top / 4)));
  const off = visible.filter(e => e.getBoundingClientRect().right > vw + 1).map(e => e.textContent.trim().slice(0, 20));
  const wrapped = visible.filter(e => e.getBoundingClientRect().height > 56).map(e => e.textContent.trim().slice(0, 20));
  return { barHeight: Math.round(bar.getBoundingClientRect().height), rows: tops.size, offscreen: off, tallItems: wrapped,
           pageOverflow: document.documentElement.scrollWidth - vw, navWidth: Math.round(r.width) };
}"""

tok = httpx.post("http://localhost:8000/auth/login", json={"email": "owner@lonestarburgers.com", "password": "Burgers2026"}).json()
store = {"access_token": tok["access_token"], "refresh_token": tok["refresh_token"], "organization_id": str(tok["organization_id"]),
         "user_id": str(tok["user_id"]), "role": "owner", "onboarding_completed": "true"}
problems = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for kind, url, auth in (("landing", "http://localhost:3000/", False), ("app", "http://localhost:3000/store", True)):
        for w in WIDTHS:
            ctx = b.new_context(viewport={"width": w, "height": 900})
            init = {"foodsavo_cookie_consent": "{\"essential\": true}", **(store if auth else {})}
            ctx.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(init)})) localStorage.setItem(k,v);")
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(600)
            res = page.evaluate(CHECK)
            page.screenshot(path=os.path.join(OUT, f"{kind}_{w}_closed.png"), clip={"x": 0, "y": 0, "width": w, "height": 140})
            menu_btn = page.locator("nav button[aria-label='Toggle menu']")
            if menu_btn.is_visible():
                menu_btn.click()
                page.wait_for_timeout(300)
                page.screenshot(path=os.path.join(OUT, f"{kind}_{w}_open.png"), clip={"x": 0, "y": 0, "width": w, "height": 640})
                res["menu"] = "button"
            else:
                res["menu"] = "inline links"
            ok = res["rows"] == 1 and not res["offscreen"] and not res["tallItems"] and res["pageOverflow"] <= 0
            print(f"{kind:8} {w:5}px  {'OK ' if ok else 'BAD'}  bar={res['barHeight']}px rows={res['rows']} menu={res['menu']}"
                  + ("" if ok else f"  offscreen={res['offscreen']} tall={res['tallItems']} overflow={res['pageOverflow']}"))
            ctx.close()
    b.close()
