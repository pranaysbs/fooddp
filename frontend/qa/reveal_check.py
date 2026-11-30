"""Landing page: every scroll-revealed element ends up visible; pricing toggle keeps cards visible;
reduced-motion users see everything immediately; no horizontal overflow."""
import os
from playwright.sync_api import sync_playwright

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)
CONSENT = "localStorage.setItem('foodsavo_cookie_consent', JSON.stringify({essential:true}));"
STATE = """() => {
  const els = [...document.querySelectorAll('[data-reveal]')];
  const hidden = els.filter(e => getComputedStyle(e).opacity < 0.99 && e.offsetParent !== null);
  return { total: els.length, hidden: hidden.length,
           sample: hidden.slice(0, 3).map(e => (e.innerText || '').trim().slice(0, 40)),
           overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
}"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for name, vp, motion in (("phone", (390, 844), "no-preference"), ("desktop", (1440, 900), "no-preference"),
                             ("phone-reduced-motion", (390, 844), "reduce")):
        ctx = b.new_context(viewport={"width": vp[0], "height": vp[1]}, reduced_motion=motion)
        ctx.add_init_script(CONSENT)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:120]))
        page.goto("http://localhost:3000/", wait_until="networkidle")
        page.wait_for_timeout(900)
        top = page.evaluate(STATE)
        if name == "phone":
            page.screenshot(path=os.path.join(OUT, "landing_top_phone.png"))
        # scroll through the whole page like a visitor
        h = page.evaluate("document.documentElement.scrollHeight")
        y = 0
        while y < h:
            y += vp[1] // 2
            page.mouse.wheel(0, vp[1] // 2)
            page.wait_for_timeout(120)
            h = page.evaluate("document.documentElement.scrollHeight")
        page.wait_for_timeout(900)
        after = page.evaluate(STATE)
        # toggle pricing; cards must stay visible
        page.locator("#pricing").scroll_into_view_if_needed()
        page.locator("#pricing").get_by_role("button", name="Annual").click()
        page.wait_for_timeout(700)
        toggled = page.evaluate(STATE)
        if name == "desktop":
            page.locator("#metrics").scroll_into_view_if_needed()
            page.wait_for_timeout(900)
            page.locator("#metrics").screenshot(path=os.path.join(OUT, "metrics_desktop.png"))
        print(f"{name:21} on load: {top['hidden']}/{top['total']} hidden (below fold) | after scrolling: "
              f"{after['hidden']} hidden {after['sample']} | after pricing toggle: {toggled['hidden']} hidden | "
              f"overflow={after['overflow']}px | js errors={errors}")
        ctx.close()
    b.close()
