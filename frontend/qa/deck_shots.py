"""Phone screenshots (390x844 @2x) of key features for the pitch deck -> frontend/qa/deck. Local API/build only."""
import json, os
import httpx
from playwright.sync_api import sync_playwright

APP, API = "http://localhost:3000", "http://localhost:8000"
OUT = os.path.join(os.path.dirname(__file__), "deck")
PAGES = [("01_landing", "/", 0), ("02_store_dashboard", "/store", 0), ("03_forecast", "/forecast", 0),
         ("04_kitchen_prep", "/prep", 0), ("05_purchasing", "/purchasing", 0), ("06_franchise_hq", "/hq", 0),
         ("07_waste", "/waste", 0), ("08_roi", "/roi", 0), ("09_import", "/import", 0),
         ("10_pos", "/integrations", 0), ("11_plans", "/plans", 0)]

os.makedirs(OUT, exist_ok=True)
tok = httpx.post(f"{API}/auth/login", json={"email": "owner@lonestarburgers.com", "password": "Burgers2026"}).json()
store = {"access_token": tok["access_token"], "refresh_token": tok["refresh_token"],
         "organization_id": str(tok["organization_id"]), "user_id": str(tok["user_id"]),
         "role": "owner", "onboarding_completed": "true", "foodsavo_cookie_consent": "{\"essential\": true}"}
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    ctx.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(store)})) localStorage.setItem(k,v);")
    page = ctx.new_page()
    for name, path, y in PAGES:
        page.goto(APP + path, wait_until="networkidle")
        page.wait_for_timeout(1500)
        if path == '/prep':
            page.fill('input[type=date]', '2026-11-18'); page.wait_for_timeout(1500)
        page.screenshot(path=os.path.join(OUT, name + ".png"))
        print(name, page.url.replace(APP, ""))
    b.close()

