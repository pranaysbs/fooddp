"""
Phone screenshots (390x844 @2x) of the India version for the pitch deck -> frontend/qa/deck_in.

Local only: API on :8000 seeded with backend/scripts/seed_demo_in.py (UPI_VPA set), frontend build on :3000.
All data shown is simulated demo data.
"""
import json
import os

import httpx
from playwright.sync_api import sync_playwright

APP, API = "http://localhost:3000", "http://localhost:8000"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deck_in")
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
PHONE = dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA)
CONSENT = "localStorage.setItem('foodsavo_cookie_consent', '{\"essential\": true}')"


def shot(page, name, path, before=None, wait=1500):
    page.goto(APP + path, wait_until="networkidle")
    page.wait_for_timeout(wait)
    if before:
        before(page)
        page.wait_for_timeout(1200)
    page.screenshot(path=os.path.join(OUT, name + ".png"))
    print(name, page.url.replace(APP, ""))


def scroll_to(selector):
    def go(page):
        # put the section at the top (below the sticky navbar), then let the reveal animation finish
        page.evaluate("(sel) => { const el = document.querySelector(sel); window.scrollTo(0, el.getBoundingClientRect().top + scrollY - 80); }", selector)
        page.wait_for_timeout(1500)
    return go

def main():
    os.makedirs(OUT, exist_ok=True)
    tok = httpx.post(f"{API}/auth/login", json={"email": "demo.owner@example.com", "password": "Spice2026x"}).json()
    assert tok.get("market") == "IN", "seed the India demo first (backend/scripts/seed_demo_in.py)"
    store = {"access_token": tok["access_token"], "refresh_token": tok["refresh_token"],
             "organization_id": str(tok["organization_id"]), "user_id": str(tok["user_id"]), "role": "owner",
             "onboarding_completed": "true", "foodsavo_market": "IN"}

    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)

        # Public pages, signed out
        pub = b.new_context(**PHONE)
        pub.add_init_script(CONSENT)
        pg = pub.new_page()
        shot(pg, "01_landing_india", "/in")
        shot(pg, "02_pricing_rupees_upi", "/in", before=scroll_to("#pricing"))
        shot(pg, "03_signup_choose_india", "/signup?market=IN")
        pub.close()

        # Signed-in pages (Spice Route Kitchens, 3 locations)
        ctx = b.new_context(**PHONE)
        ctx.add_init_script(CONSENT)
        ctx.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(store)})) localStorage.setItem(k,v);")
        pg = ctx.new_page()
        shot(pg, "04_store_dashboard", "/store")
        shot(pg, "05_demand_forecast", "/forecast")

        def prep_tomorrow(page):
            iso = page.evaluate("(() => { const d = new Date(); d.setDate(d.getDate() + 1); "
                                "return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); })()")
            page.fill("input[type=date]", iso)
            page.locator("body").click(position={"x": 5, "y": 300})   # close the date picker focus
        shot(pg, "06_kitchen_prep_list", "/prep", before=prep_tomorrow)
        shot(pg, "07_purchasing_kg_rupees", "/purchasing")
        shot(pg, "08_franchise_hq", "/hq")
        shot(pg, "09_waste_tracking_kg", "/waste")
        shot(pg, "10_roi_savings_rupees", "/roi")
        shot(pg, "11_indian_dish_picker", "/recipes",
             before=lambda page: page.get_by_role("button", name="Add Indian dishes").click())
        shot(pg, "12_recipes_grams", "/recipes")

        def choose_growth(page):
            btn = page.get_by_role("button", name="Choose Growth")
            if btn.count():
                btn.click()
                page.wait_for_selector("text=Open UPI app", timeout=15000)
            page.evaluate("window.scrollTo(0, 0)")
        shot(pg, "13_plans_pay_by_upi", "/plans", before=choose_growth)
        shot(pg, "14_import_billing_report", "/import")
        shot(pg, "15_classic_dashboard", "/dashboard", wait=2500)
        shot(pg, "16_analytics_kg_rupees", "/analytics", wait=2500, before=lambda page: page.evaluate("() => { const h = [...document.querySelectorAll('h1')].find(e => e.innerText.includes('Insights')); window.scrollTo(0, h.getBoundingClientRect().top + scrollY - 80); }"))
        b.close()
    print("screenshots in", OUT)


if __name__ == "__main__":
    main()
