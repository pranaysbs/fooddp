"""India market: INR billing by UPI, Indian holidays, starter menu, and proof that US behaviour is unchanged."""
from datetime import date, timedelta

import pytest

from app.markets import format_money, holiday_name, plan_price_minor, use_market
from tests.conftest import register
from tests.test_core import make_location

ADMIN_EMAIL = "staff@foodsavo.com"
UPI_ID = "foodsavo@okhdfcbank"


def india(client, name="Spice Route"):
    return register(client, name, country="IN")


def make_in_location(client, org, name="Bengaluru - Indiranagar", **extra):
    body = {"name": name, "city": "Bengaluru", "state": "Karnataka", "zip_code": "560038", **extra}
    res = client.post(f"/organizations/{org['org_id']}/locations", json=body, headers=org["headers"])
    assert res.status_code == 200, res.text
    return res.json()


@pytest.fixture()
def upi_on(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "UPI_VPA", UPI_ID)
    monkeypatch.setattr(settings, "PLATFORM_ADMIN_EMAILS", ADMIN_EMAIL)


def admin_headers(client):
    r = client.post("/auth/login", json={"email": ADMIN_EMAIL, "password": "StaffPassw0rd"})
    if r.status_code != 200:
        r = client.post("/auth/signup", json={"email": ADMIN_EMAIL, "password": "StaffPassw0rd",
                                              "full_name": "FoodSavo Staff", "business_name": "FoodSavo HQ"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---- Market is chosen at signup and reported back ---------------------------

def test_signup_market_and_defaults(client):
    org = india(client)
    me = client.get("/auth/me", headers=org["headers"]).json()
    assert me["market"] == "IN" and me["currency"] == "INR"
    us = register(client, "US Diner")
    me_us = client.get("/auth/me", headers=us["headers"]).json()
    assert me_us["market"] == "US" and me_us["currency"] == "USD"
    # Unknown or missing country falls back to the US, never to a half-configured market
    r = client.post("/auth/signup", json={"email": "odd-country@example.com", "password": "Passw0rdOK",
                                          "full_name": "Odd Country", "business_name": "Odd Co", "country": "ZZ"})
    assert r.status_code == 200 and r.json()["market"] == "US"
    # Login reports it too
    login = client.post("/auth/login", json={"email": org["email"], "password": "Passw0rdOK"}).json()
    assert login["market"] == "IN" and login["currency"] == "INR"


def test_meal_prediction_uses_own_location_and_indian_festivals(client):
    org = india(client, "Predict IN")
    h = org["headers"]
    loc = make_in_location(client, org)
    diwali = client.post("/predictions/", json={"location_id": loc["id"], "date": "2026-11-08", "meal_type": "lunch",
                                                "is_holiday": False, "has_event": False, "weather": "clear"}, headers=h)
    assert diwali.status_code == 200, diwali.text
    assert diwali.json()["is_holiday"] is True and diwali.json()["holiday_name"] == "Diwali"
    normal = client.post("/predictions/", json={"location_id": loc["id"], "date": "2026-11-12", "meal_type": "lunch",
                                                "is_holiday": False, "has_event": False, "weather": "clear"}, headers=h).json()
    assert normal["is_holiday"] is False and normal["holiday_name"] is None
    # Another organization's location id is refused (the page used to send id 1 for everyone)
    other = india(client, "Predict Other")
    assert client.post("/predictions/", json={"location_id": loc["id"], "date": "2026-11-12", "meal_type": "lunch",
                                              "is_holiday": False, "has_event": False, "weather": "clear"},
                       headers=other["headers"]).status_code == 404
    # US accounts don't get Indian festivals
    us = register(client, "Predict US")
    us_loc = make_location(client, us)
    r = client.post("/predictions/", json={"location_id": us_loc["id"], "date": "2026-11-08", "meal_type": "lunch",
                                           "is_holiday": False, "has_event": False, "weather": "clear"}, headers=us["headers"]).json()
    assert r["is_holiday"] is False


def test_login_says_where_to_go(client):
    """Login carries has_locations / first_location_id so the app can skip an extra request before opening."""
    org = india(client, "Login Extras")
    first = client.post("/auth/login", json={"email": org["email"], "password": "Passw0rdOK"}).json()
    assert first["has_locations"] is False and first["first_location_id"] is None and first["is_platform_admin"] is False
    loc = make_in_location(client, org)
    again = client.post("/auth/login", json={"email": org["email"], "password": "Passw0rdOK"}).json()
    assert again["has_locations"] is True and again["first_location_id"] == loc["id"]


def test_location_timezone_defaults_follow_market(client):
    assert make_in_location(client, india(client))["timezone"] == "Asia/Kolkata"
    us = register(client, "US Tz")
    res = client.post(f"/organizations/{us['org_id']}/locations", json={"name": "Main"}, headers=us["headers"])
    assert res.json()["timezone"] == "America/New_York"
    explicit = client.post(f"/organizations/{us['org_id']}/locations",
                           json={"name": "Second", "timezone": "America/Chicago"}, headers=us["headers"])
    # Trial allows multiple locations; explicit time zone is respected
    assert explicit.json()["timezone"] == "America/Chicago"


# ---- Prices -----------------------------------------------------------------

def test_plan_catalog_per_market(client):
    inr = client.get("/billing/plans?market=IN").json()
    by = {p["code"]: p for p in inr["plans"]}
    assert inr["currency"] == "INR" and inr["symbol"] == "₹"
    assert by["starter"]["price_per_location_month"] == 999 and by["starter"]["price_per_location_year"] == 9990
    assert by["growth"]["price_per_location_month"] == 1999 and by["growth"]["price_per_location_year"] == 19990
    assert by["enterprise"]["custom_pricing"] is True and by["enterprise"]["price_per_location_month"] is None
    assert by["growth"]["price_per_location_month_usd"] is None      # no dollar figure for rupee prices
    assert "POS sync" not in by["growth"]["description"]            # Square isn't offered in India
    assert "POS sync" in {p["code"]: p for p in client.get("/billing/plans").json()["plans"]}["growth"]["description"]
    usd = client.get("/billing/plans").json()
    by_us = {p["code"]: p for p in usd["plans"]}
    assert usd["currency"] == "USD"
    assert by_us["starter"]["price_per_location_month_usd"] == 49 and by_us["growth"]["price_per_location_month_usd"] == 99
    assert plan_price_minor("IN", "growth", "year") == 1999000 and plan_price_minor("US", "growth", "year") == 99000


def test_format_money_indian_grouping():
    assert format_money(1234567.5, "INR") == "₹12,34,567.50"
    assert format_money(999, "INR", 0) == "₹999"
    assert format_money(100000, "INR", 0) == "₹1,00,000"
    assert format_money(1234567.5, "USD") == "$1,234,567.50"
    assert format_money(-4500, "INR", 0) == "-₹4,500"


# ---- UPI billing ------------------------------------------------------------

def test_india_pilot_mode_until_upi_is_configured(client):
    org = india(client)
    make_in_location(client, org)
    assert client.get("/billing/plans?market=IN").json()["pilot_mode"] is True
    assert client.get("/billing/status", headers=org["headers"]).json()["pilot_mode"] is True
    r = client.post("/billing/payment-requests", json={"plan_code": "growth"}, headers=org["headers"])
    assert r.status_code == 409


def test_upi_full_flow(client, upi_on):
    org = india(client, "Dosa Corner")
    h = org["headers"]
    for n in ("Indiranagar", "Koramangala", "Whitefield"):
        make_in_location(client, org, n)
    admin = admin_headers(client)

    catalog = client.get("/billing/plans?market=IN").json()
    assert catalog["pilot_mode"] is False and catalog["payment_method"]["provider"] == "upi"
    assert catalog["payment_method"]["upi_id"] == UPI_ID
    status = client.get("/billing/status", headers=h).json()
    assert status["market"] == "IN" and status["currency"] == "INR" and status["pilot_mode"] is False

    # The server prices the request in rupees from the organization's own market
    req = client.post("/billing/payment-requests", json={"plan_code": "growth", "interval": "month", "locations": 1},
                      headers=h).json()
    assert req["locations"] == 3 and req["amount"] == 5997.0 and req["currency"] == "INR" and req["method"] == "upi"
    assert req["amount_usd"] is None and req["paypal_url"] is None
    assert req["upi_url"].startswith("upi://pay?") and f"pa={UPI_ID.replace('@', '%40')}" in req["upi_url"]
    assert "am=5997.00" in req["upi_url"] and "cu=INR" in req["upi_url"] and req["reference"] in req["upi_url"]
    assert "₹5,997.00" in req["instructions"] and UPI_ID in req["instructions"]

    # UTR must be 12 digits; PayPal-style IDs are rejected for UPI requests
    for bad in ("abc", "8AB12345CD6789012", "12345678901"):
        assert client.post(f"/billing/payment-requests/{req['id']}/submit", json={"transaction_id": bad},
                           headers=h).status_code == 400
    ok = client.post(f"/billing/payment-requests/{req['id']}/submit",
                     json={"transaction_id": "4261 8837 1029"}, headers=h)
    assert ok.status_code == 200 and ok.json()["status"] == "submitted" and ok.json()["transaction_id"] == "426188371029"
    assert client.get("/billing/status", headers=h).json()["state"] == "trial"      # not paid until staff confirm

    # Customers can't confirm; staff must match the amount or override it
    assert client.post(f"/billing/admin/payment-requests/{req['id']}/confirm", json={}, headers=h).status_code == 404
    mismatch = client.post(f"/billing/admin/payment-requests/{req['id']}/confirm", json={"amount_received": 5000}, headers=admin)
    assert mismatch.status_code == 400 and "₹5,000.00" in mismatch.json()["detail"]
    done = client.post(f"/billing/admin/payment-requests/{req['id']}/confirm", json={"amount_received": 5997}, headers=admin)
    assert done.status_code == 200 and done.json()["status"] == "confirmed"
    st = client.get("/billing/status", headers=h).json()
    assert st["state"] == "active" and st["plan_code"] == "growth" and st["max_locations"] == 3

    hist = client.get("/billing/history", headers=h).json()
    assert len(hist) == 1 and hist[0]["amount"] == 5997.0 and hist[0]["currency"] == "INR"
    assert hist[0]["amount_usd"] is None and hist[0]["gateway"] == "upi"

    # The same UTR can't pay twice
    again = client.post("/billing/payment-requests", json={"plan_code": "growth"}, headers=h).json()
    assert client.post(f"/billing/payment-requests/{again['id']}/submit", json={"transaction_id": "426188371029"},
                       headers=h).status_code == 409

    # Yearly = 10 x monthly; enterprise stays custom
    yearly = client.post("/billing/payment-requests", json={"plan_code": "starter", "interval": "year"}, headers=h).json()
    assert yearly["amount"] == 3 * 9990 and yearly["currency"] == "INR"
    assert client.post("/billing/payment-requests", json={"plan_code": "enterprise"}, headers=h).status_code == 400


def test_us_billing_is_unaffected_by_upi_setting(client, upi_on):
    """UPI configured, PayPal not: US customers stay in pilot mode and never see rupee prices."""
    org = register(client, "US Only")
    assert client.get("/billing/status", headers=org["headers"]).json()["pilot_mode"] is True
    assert client.get("/billing/plans").json()["pilot_mode"] is True
    assert client.post("/billing/payment-requests", json={"plan_code": "growth"}, headers=org["headers"]).status_code == 409


# ---- Calendar ---------------------------------------------------------------

def test_indian_and_us_holidays_do_not_leak():
    assert holiday_name(date(2026, 11, 8), "IN") == "Diwali"
    assert holiday_name(date(2026, 3, 4), "IN") == "Holi"
    assert holiday_name(date(2026, 1, 26), "IN") == "Republic Day"
    assert holiday_name(date(2026, 11, 26), "IN") is None            # US Thanksgiving
    assert holiday_name(date(2026, 11, 26), "US") == "Thanksgiving Day"
    assert holiday_name(date(2026, 11, 8), "US") is None
    with use_market("IN"):
        assert holiday_name(date(2026, 11, 8)) == "Diwali"
    assert holiday_name(date(2026, 11, 8)) is None                   # context restored


def test_forecast_runs_for_an_indian_organization(client):
    org = india(client, "Tiffin House")
    loc = make_in_location(client, org)
    today = date.today()
    rows = []
    for i in range(60, 0, -1):
        d = today - timedelta(days=i)
        for name, base in (("Masala Dosa", 60), ("Idli (2 pcs)", 80)):
            rows.append({"sale_date": d.isoformat(), "menu_item_name": name, "quantity": base + (d.weekday() * 3),
                         "revenue": (base + d.weekday() * 3) * 120})
    assert client.post("/sales/items", json={"location_id": loc["id"], "rows": rows}, headers=org["headers"]).status_code == 200
    res = client.post("/forecast/generate", json={"location_id": loc["id"], "horizon_days": 7}, headers=org["headers"])
    assert res.status_code == 200 and res.json()["method"] in ("xgboost", "seasonal_naive")


# ---- ROI in rupees and kilograms ----------------------------------------------

def test_roi_report_uses_inr_and_kg(client):
    org = india(client, "Thali Co")
    loc = make_in_location(client, org)
    h = org["headers"]
    summary = client.get("/roi/summary", headers=h).json()
    assert summary["currency"] == "INR"
    month = date.today().strftime("%Y-%m")
    csv_text = client.get(f"/roi/report.csv?month={month}&location_id={loc['id']}", headers=h).text
    assert "Waste (kg)" in csv_text and "Waste cost (INR)" in csv_text and "USD" not in csv_text
    us = register(client, "US Roi")
    us_csv = client.get(f"/roi/report.csv?month={month}", headers=us["headers"]).text
    assert "Waste (lb)" in us_csv and "Waste cost (USD)" in us_csv and "INR" not in us_csv


# ---- Classic dashboard / analytics, meal logs in kg ----------------------------

def _import(client, h, kind, name, text, loc_id):
    p = client.post("/importer/preview", data={"import_type": kind},
                    files={"file": (name, text.encode(), "text/csv")}, headers=h).json()
    mapping = {k: v for k, v in p["suggested_mapping"].items() if v}
    r = client.post("/importer/confirm", json={"upload_key": p["upload_key"], "import_type": kind,
                                               "mapping": mapping, "location_id": loc_id}, headers=h)
    assert r.status_code == 200, r.text
    return r.json(), mapping


def test_meal_log_kg_columns_and_inr_analytics(client):
    org = india(client, "Analytics IN")
    h = org["headers"]
    loc = make_in_location(client, org)
    d = date.today() - timedelta(days=2)
    csv_text = ("date,meal_type,actual_count,main_prepared_kg,side_prepared_kg,starch_prepared_kg,"
                "main_wasted_kg,side_wasted_kg,starch_wasted_kg\n"
                f"{d.isoformat()},lunch,200,40,20,10,4.536,2,1\n")
    res, mapping = _import(client, h, "csv_sales", "logs.csv", csv_text, loc["id"])
    assert res["rows_imported"] == 1
    assert mapping["main_wasted"] == "main_wasted_kg" and mapping["side_prepared"] == "side_prepared_kg"
    s = client.get(f"/analytics/summary?location_id={loc['id']}&days=30", headers=h).json()
    # 4.536 + 2 + 1 kg = 7.536 kg = 16.614 lb stored; shown back as kg
    assert s["currency"] == "INR" and abs(s["total_waste_lbs"] - 16.61) < 0.02
    assert abs(s["estimated_waste_cost_usd"] - 7.536 * 150) < 1.0            # ₹150/kg estimate
    assert any("7.5 kg" in i for i in s["key_insights"]) and any("₹" in i for i in s["key_insights"])
    fc = client.get(f"/analytics/food-cost?location_id={loc['id']}&days=30", headers=h).json()
    assert fc["currency"] == "INR" and abs(fc["total_cost_estimated_usd"] - (40 * 250 + 20 * 80 + 10 * 60)) < 2
    assert client.get("/dashboard/stats", headers=h).json()["currency"] == "INR"


def test_us_meal_logs_and_analytics_unchanged(client):
    org = register(client, "Analytics US")
    h = org["headers"]
    loc = make_location(client, org)
    d = date.today() - timedelta(days=2)
    csv_text = (f"date,meal_type,actual_count,main_wasted_lbs,side_wasted_lbs,starch_wasted_lbs\n"
                f"{d.isoformat()},lunch,100,10,5,1\n")
    _import(client, h, "csv_sales", "logs.csv", csv_text, loc["id"])
    s = client.get(f"/analytics/summary?location_id={loc['id']}&days=30", headers=h).json()
    assert s["currency"] == "USD" and s["total_waste_lbs"] == 16 and s["estimated_waste_cost_usd"] == 48.0
    assert any("16.0 lbs" in i for i in s["key_insights"]) and any("$48.00" in i for i in s["key_insights"])


def test_ingredient_names_are_not_duplicated(client):
    org = india(client, "Dedupe Co")
    h = org["headers"]
    a = client.post("/menu/ingredients", json={"name": "Basmati Rice", "unit": "kg", "unit_cost": 0}, headers=h).json()
    b = client.post("/menu/ingredients", json={"name": "basmati rice ", "unit": "kg", "unit_cost": 110}, headers=h).json()
    assert a["id"] == b["id"] and b["unit_cost"] == 110
    assert [i["name"] for i in client.get("/menu/ingredients", headers=h).json()].count("Basmati Rice") == 1


# ---- Starter menu -----------------------------------------------------------

def test_starter_pack_data_is_consistent():
    from app.starter_packs import INDIA_DISHES, INGREDIENT_UNITS, _check
    from app.units import convert
    _check()
    assert len(INDIA_DISHES) >= 30
    assert convert(150, "g", "kg") == pytest.approx(0.15) and convert(40, "ml", "l") == pytest.approx(0.04)
    used = {i for *_, lines in INDIA_DISHES for i, _q, _u in lines}
    assert used <= set(INGREDIENT_UNITS)


def test_starter_pack_import_flow(client):
    org = india(client, "Biryani Bhavan")
    h = org["headers"]
    loc = make_in_location(client, org)
    listing = client.get(f"/starter-packs?location_id={loc['id']}", headers=h).json()
    assert listing["market"] == "IN" and listing["currency"] == "INR" and listing["available"] is True
    cats = {c["category"] for c in listing["categories"]}
    assert {"Rice & Biryani", "North Indian", "South Indian", "Beverages", "Desserts"} <= cats
    assert all(not d["already_added"] for c in listing["categories"] for d in c["dishes"])

    res = client.post("/starter-packs/import", json={"location_id": loc["id"],
                                                     "dish_keys": ["chicken-biryani", "masala-dosa", "masala-chai"]}, headers=h)
    assert res.status_code == 200, res.text
    assert sorted(res.json()["added"]) == ["Chicken Biryani", "Masala Chai", "Masala Dosa"]

    items = {i["dish_name"]: i for i in client.get(f"/menu/location/{loc['id']}/items", headers=h).json()}
    assert items["Chicken Biryani"]["selling_price"] == 280 and items["Masala Chai"]["category"] == "Beverages"
    ings = {i["name"]: i for i in client.get("/menu/ingredients", headers=h).json()}
    assert ings["Basmati Rice"]["unit"] == "kg" and ings["Milk"]["unit"] == "l" and ings["Cooking Oil"]["unit"] == "l"
    assert ings["Basmati Rice"]["unit_cost"] is None            # costs are never invented
    # Shared ingredients (e.g. Onion used by biryani and dosa) exist once
    assert len([n for n in ings if n == "Onion"]) == 1

    # Re-importing skips what is already on the menu; the listing flags it
    again = client.post("/starter-packs/import", json={"location_id": loc["id"],
                                                       "dish_keys": ["chicken-biryani", "idli"]}, headers=h).json()
    assert again["added"] == ["Idli (2 pcs)"] and again["skipped_existing"] == ["Chicken Biryani"]
    listing2 = client.get(f"/starter-packs?location_id={loc['id']}", headers=h).json()
    flagged = {d["name"] for c in listing2["categories"] for d in c["dishes"] if d["already_added"]}
    assert flagged == {"Chicken Biryani", "Masala Dosa", "Masala Chai", "Idli (2 pcs)"}

    assert client.post("/starter-packs/import", json={"location_id": loc["id"], "dish_keys": ["nope"]},
                       headers=h).status_code == 400


def test_starter_pack_isolation_and_us(client):
    org = india(client, "Pack A")
    other = india(client, "Pack B")
    loc = make_in_location(client, org)
    # Another organization can't import into this location
    assert client.post("/starter-packs/import", json={"location_id": loc["id"], "dish_keys": ["idli"]},
                       headers=other["headers"]).status_code == 404
    # US organizations have no starter menu, and importing is refused
    us = register(client, "US Pack")
    us_loc = make_location(client, us)
    listing = client.get("/starter-packs", headers=us["headers"]).json()
    assert listing["market"] == "US" and listing["available"] is False and listing["categories"] == []
    assert client.post("/starter-packs/import", json={"location_id": us_loc["id"], "dish_keys": ["idli"]},
                       headers=us["headers"]).status_code == 400
