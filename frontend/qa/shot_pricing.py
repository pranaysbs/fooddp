"""Screenshot landing pricing (monthly + annual) and FAQ at phone/tablet/laptop widths."""
import os
from playwright.sync_api import sync_playwright

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for w in (390, 820, 1280):
        ctx = b.new_context(viewport={"width": w, "height": 900})
        ctx.add_init_script("localStorage.setItem('foodsavo_cookie_consent', JSON.stringify({essential:true}));")
        page = ctx.new_page()
        page.goto("http://localhost:3000/", wait_until="networkidle", timeout=60000)
        sec = page.locator("#pricing")
        sec.scroll_into_view_if_needed()
        sec.screenshot(path=os.path.join(OUT, f"pricing_{w}_monthly.png"))
        sec.get_by_role("button", name="Annual").click()
        page.wait_for_timeout(300)
        sec.screenshot(path=os.path.join(OUT, f"pricing_{w}_annual.png"))
        if w == 390:
            faq = page.locator("#faq")
            faq.locator("button").first.click()
            page.wait_for_timeout(300)
            faq.screenshot(path=os.path.join(OUT, "faq_390.png"))
            print("faq items:", faq.locator("button[aria-expanded]").count())
        print(w, "overflow px:", page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"))
        ctx.close()
    b.close()
