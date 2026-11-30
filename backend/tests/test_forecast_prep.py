"""
Forecast → prep plan → ingredient requirements → purchasing, plus the pure
calculation units these depend on.
"""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from tests.conftest import register
from tests.test_core import make_location


# ---- Units & calendar -------------------------------------------------------

def test_unit_conversion():
    from app.units import convert
    assert convert(1, "lb", "oz") == 16
    assert round(convert(1, "gal", "fl oz"), 6) == 128
    assert round(convert(500, "g", "lb"), 3) == 1.102
    assert convert(2, "lbs", "LB") == 2
    assert convert(1, "each", "lb") is None      # count ↔ weight needs a rule, not a guess
    assert convert(1, "cup", "oz") is None       # volume ↔ weight is not assumed


def test_us_holidays():
    from app.us_calendar import holiday_name
    assert holiday_name(date(2026, 11, 26)) == "Thanksgiving Day"
    assert holiday_name(date(2026, 7, 4)) == "Independence Day"
    assert holiday_name(date(2026, 7, 3)) == "Independence Day (observed)"   # July 4 2026 is Saturday
    assert holiday_name(date(2026, 5, 25)) == "Memorial Day"
    assert holiday_name(date(2026, 11, 17)) is None


def test_purchase_rounding():
    from app.routers.purchasing import round_order
    assert round_order(23.0, 10, None) == (30.0, 3)       # 3 cases of 10 lb
    assert round_order(2.0, None, 5) == (5.0, None)       # supplier minimum
    assert round_order(4.2, None, None) == (5.0, None)


# ---- Forecast engine --------------------------------------------------------

def _synthetic_sales(days=120, start=date(2026, 7, 1), closed_monday=True, seed=1):
    rng = np.random.default_rng(seed)
    mult = [0 if closed_monday else 1.0, 0.9, 1.0, 1.0, 1.2, 1.6, 1.4]
    rows = []
    for i in range(days):
        d = start + timedelta(days=i)
        if closed_monday and d.weekday() == 0:
            continue
        for item, base in [("Chicken Burger", 120), ("Fries", 180)]:
            q = max(0, round(rng.normal(base * mult[d.weekday()], base * 0.08)))
            rows.append({"sale_date": d, "menu_item_name": item, "quantity": q,
                         "daypart": "lunch", "revenue": q * 9.0})
    return pd.DataFrame(rows)


def test_metrics_definitions():
    from app.ml.item_forecast import error_metrics
    m = error_metrics(np.array([10, 20, 30]), np.array([12, 18, 36]))
    assert m["mae"] == pytest.approx(10 / 3, rel=1e-3)
    assert m["wape"] == pytest.approx(10 / 60, rel=1e-3)
    assert m["bias_pct"] == pytest.approx(6 / 60, rel=1e-3)   # over-forecast is positive


def test_seasonal_naive_uses_same_weekday():
    from app.ml.item_forecast import build_daily_matrix, origin_stats, seasonal_naive
    df = _synthetic_sales(days=21)
    qty, price, open_days = build_daily_matrix(df)
    origin = open_days[-1]
    stats = origin_stats(qty["Fries"], price["Fries"], origin)
    target = origin + timedelta(days=3)
    expected = qty["Fries"][[d for d in qty.index if d.weekday() == target.weekday()][-1]]
    assert seasonal_naive(stats, target) == expected


def test_forecast_backtest_and_pattern():
    from app.ml.item_forecast import forecast_location
    df = _synthetic_sales()
    last = df["sale_date"].max()
    out = forecast_location(df, last + timedelta(days=1), 14)
    assert out.method in ("xgboost", "seasonal_naive")
    assert out.metrics["seasonal_naive"]["wape"] < 0.15
    fries = next(i for i in out.items if i.item == "Fries")
    assert fries.sufficiency == "sufficient"
    by_day = dict(zip(fries.dates, fries.predicted))
    sats = [v for d, v in by_day.items() if d.weekday() == 5]
    tues = [v for d, v in by_day.items() if d.weekday() == 1]
    mons = [v for d, v in by_day.items() if d.weekday() == 0]
    assert min(sats) > max(tues)                   # learned the weekly pattern
    assert all(v == 0 for v in mons)               # closed day inferred from history
    assert fries.lower[0] is not None and fries.lower[0] <= fries.predicted[0] <= fries.upper[0]


def test_cold_start_is_conservative_and_labelled():
    from app.ml.item_forecast import forecast_location
    df = _synthetic_sales(days=10, closed_monday=False)
    out = forecast_location(df, df["sale_date"].max() + timedelta(days=1), 7)
    assert out.method == "cold_start"
    item = out.items[0]
    assert item.sufficiency == "insufficient"
    assert all(l is None for l in item.lower)      # no fabricated uncertainty range
    assert "days of sales" in item.explanations[0]["action"]


def test_30_day_horizon_needs_history():
    from app.ml.item_forecast import forecast_location
    df = _synthetic_sales(days=60)
    out = forecast_location(df, df["sale_date"].max() + timedelta(days=1), 30)
    assert out.horizon_days == 14 and out.horizon_note


# ---- API flow ---------------------------------------------------------------

def _seed_menu_inventory(client, org, loc_id):
    h = org["headers"]
    chicken = client.post("/menu/ingredients", json={"name": "Chicken Breast", "unit": "lb", "unit_cost": 3.5,
                                                     "pack_size": 40, "lead_time_days": 1}, headers=h).json()
    buns = client.post("/menu/ingredients", json={"name": "Burger Buns", "unit": "each", "unit_cost": 0.3,
                                                  "pack_size": 48}, headers=h).json()
    menu = client.post("/menu/", json={"name": "Main", "location_id": loc_id, "items": [
        {"dish_name": "Chicken Burger", "serving_size": 6, "selling_price": 12.99, "cost_per_serving": 3.0},
        {"dish_name": "Fries", "serving_size": 5, "selling_price": 4.99, "cost_per_serving": 0.8},
    ]}, headers=h)
    assert menu.status_code == 200, menu.text
    items = client.get(f"/menu/location/{loc_id}/items", headers=h).json()
    burger = next(i for i in items if i["dish_name"] == "Chicken Burger")
    r = client.put(f"/menu/items/{burger['id']}/recipes", json=[
        {"ingredient_name": "Chicken Breast", "ingredient_id": chicken["id"], "quantity": 5, "unit": "oz",
         "yield_pct": 80},
        {"ingredient_name": "Burger Buns", "ingredient_id": buns["id"], "quantity": 1, "unit": "each"},
    ], headers=h)
    assert r.status_code == 200, r.text
    for ing_id, stock in ((chicken["id"], 20.0), (buns["id"], 30.0)):
        res = client.post(f"/inventory/?location_id={loc_id}&ingredient_id={ing_id}",
                          json={"current_stock": stock, "reorder_level": 5, "avg_daily_usage": 0},
                          headers=h)
        assert res.status_code == 200, res.text
    return chicken, buns, burger


def _post_sales(client, org, loc_id, df):
    rows = [{"sale_date": r.sale_date.isoformat(), "menu_item_name": r.menu_item_name,
             "quantity": float(r.quantity), "daypart": r.daypart, "revenue": r.revenue}
            for r in df.itertuples()]
    for i in range(0, len(rows), 500):
        res = client.post("/sales/items", json={"location_id": loc_id, "rows": rows[i:i + 500]},
                          headers=org["headers"])
        assert res.status_code == 200, res.text


def test_end_to_end_forecast_prep_purchasing(client):
    from app.us_calendar import local_today
    org = register(client, "E2E Burgers")
    loc = make_location(client, org, "E2E Store")
    h = org["headers"]
    chicken, buns, burger = _seed_menu_inventory(client, org, loc["id"])

    today = local_today("America/Chicago")
    df = _synthetic_sales(days=90, start=today - timedelta(days=90), closed_monday=False)
    _post_sales(client, org, loc["id"], df)

    # duplicate submission is skipped, not double counted
    dup = client.post("/sales/items", json={"location_id": loc["id"], "rows": [{
        "sale_date": df.iloc[0].sale_date.isoformat(), "menu_item_name": "chicken burger",
        "quantity": 5, "daypart": "lunch"}]}, headers=h).json()
    assert dup["skipped_duplicates"] == 1

    gen = client.post("/forecast/generate", json={"location_id": loc["id"], "horizon_days": 7}, headers=h)
    assert gen.status_code == 200, gen.text
    g = gen.json()
    assert g["model_version"] == 1 and g["method"] in ("xgboost", "seasonal_naive")
    assert "weather" in g["features_not_used"]
    day1 = next(i for i in g["items"] if i["menu_item_name"] == "Chicken Burger")["days"][0]
    assert set(day1["explanation"]) >= {"comparison", "drivers", "confidence", "data_sufficiency", "action"}

    again = client.post("/forecast/generate", json={"location_id": loc["id"], "horizon_days": 7}, headers=h).json()
    assert again["model_version"] == 2
    runs = client.get(f"/forecast/runs?location_id={loc['id']}", headers=h).json()
    assert [r["version"] for r in runs] == [2, 1]
    stored = client.get(f"/forecast?location_id={loc['id']}", headers=h).json()
    assert len(stored["forecasts"]) == 14          # 2 items × 7 days, older run replaced

    tomorrow = today + timedelta(days=1)
    plan = client.post("/prep/plan/generate", json={"location_id": loc["id"], "prep_date": tomorrow.isoformat()},
                       headers=h)
    assert plan.status_code == 200, plan.text
    p = client.get(f"/prep/plan?location_id={loc['id']}&prep_date={tomorrow.isoformat()}", headers=h).json()
    burger_task = next(t for t in p["tasks"] if t["menu_item_name"] == "Chicken Burger")
    servings = burger_task["planned_qty"]

    reqs = {r["ingredient_name"]: r for r in p["requirements"]["ingredients"]}
    # 5 oz at 80% yield = 6.25 oz purchased per burger → lb
    assert reqs["Chicken Breast"]["required_qty"] == pytest.approx(servings * 6.25 / 16, rel=1e-3)
    assert reqs["Burger Buns"]["required_qty"] == pytest.approx(servings, rel=1e-6)
    assert reqs["Chicken Breast"]["shortfall_qty"] == pytest.approx(max(0, servings * 6.25 / 16 - 20), abs=1e-3)
    # Fries has no recipe: reported, not estimated with a generic ratio
    assert any(i["menu_item_name"] == "Fries" for i in p["requirements"]["items_without_recipe"])

    # Kitchen staff marks done with actuals; regenerate keeps the touched task
    upd = client.patch(f"/prep/tasks/{burger_task['id']}",
                       json={"status": "done", "actual_prepared_qty": servings - 5, "shortage_qty": 3}, headers=h)
    assert upd.status_code == 200 and upd.json()["status"] == "done"
    client.post("/prep/plan/generate", json={"location_id": loc["id"], "prep_date": tomorrow.isoformat()}, headers=h)
    p2 = client.get(f"/prep/plan?location_id={loc['id']}&prep_date={tomorrow.isoformat()}", headers=h).json()
    kept = next(t for t in p2["tasks"] if t["menu_item_name"] == "Chicken Burger")
    assert kept["id"] == burger_task["id"] and kept["actual_prepared_qty"] == servings - 5

    # Purchasing uses forecast × recipes, subtracts stock, rounds to packs
    pr = client.get(f"/purchasing/recommendations?location_id={loc['id']}&horizon_days=7", headers=h).json()
    recs = {r["ingredient_name"]: r for r in pr["recommendations"]}
    c = recs["Chicken Breast"]
    assert c["usage_source"] == "forecast_recipes"
    assert c["to_purchase"] % 40 == 0 and c["packs"] >= 1
    assert c["to_purchase"] >= c["predicted_usage"] + c["safety_stock"] - c["current_stock"]
    assert recs["Burger Buns"]["to_purchase"] % 48 == 0


def test_cannot_mix_units_silently(client):
    org = register(client, "Units Co")
    loc = make_location(client, org)
    h = org["headers"]
    ing = client.post("/menu/ingredients", json={"name": "Lettuce", "unit": "lb", "unit_cost": 1.0}, headers=h).json()
    client.post("/menu/", json={"name": "M", "location_id": loc["id"], "items": [
        {"dish_name": "Salad", "serving_size": 5, "selling_price": 8, "cost_per_serving": 2}]}, headers=h)
    item = client.get(f"/menu/location/{loc['id']}/items", headers=h).json()[0]
    client.put(f"/menu/items/{item['id']}/recipes", json=[
        {"ingredient_name": "Lettuce", "ingredient_id": ing["id"], "quantity": 2, "unit": "cup"}], headers=h)
    from app.database import SessionLocal
    from app.requirements_calc import ingredient_requirements
    db = SessionLocal()
    try:
        out = ingredient_requirements(db, org["org_id"], loc["id"], [(date.today(), "Salad", 10)])
    finally:
        db.close()
    assert out["ingredients"] == []
    assert out["issues"] and "cup" in out["issues"][0]


def test_bad_recipe_unit_rejected(client, org_a):
    loc = make_location(client, org_a)
    h = org_a["headers"]
    client.post("/menu/", json={"name": "M", "location_id": loc["id"], "items": [
        {"dish_name": "Soup", "serving_size": 8, "selling_price": 6, "cost_per_serving": 1}]}, headers=h)
    item = client.get(f"/menu/location/{loc['id']}/items", headers=h).json()[0]
    r = client.put(f"/menu/items/{item['id']}/recipes",
                   json=[{"ingredient_name": "Stock", "quantity": 1, "unit": "splash"}], headers=h)
    assert r.status_code == 400


# ---- Tenant isolation for the new endpoints ---------------------------------

def test_forecast_prep_isolation(client, org_a, org_b):
    loc_a = make_location(client, org_a)
    hb = org_b["headers"]
    lid = loc_a["id"]
    assert client.post("/sales/items", json={"location_id": lid, "rows": [
        {"sale_date": "2026-11-01", "menu_item_name": "x", "quantity": 1}]}, headers=hb).status_code == 404
    assert client.get(f"/sales/items?location_id={lid}", headers=hb).status_code == 404
    assert client.post("/forecast/generate", json={"location_id": lid}, headers=hb).status_code == 404
    assert client.get(f"/forecast?location_id={lid}", headers=hb).status_code == 404
    assert client.get(f"/forecast/accuracy?location_id={lid}", headers=hb).status_code == 404
    assert client.get(f"/forecast/runs?location_id={lid}", headers=hb).status_code == 404
    assert client.get(f"/prep/plan?location_id={lid}", headers=hb).status_code == 404
    assert client.get(f"/prep/requirements?location_id={lid}", headers=hb).status_code == 404
    assert client.post("/prep/plan/generate", json={"location_id": lid}, headers=hb).status_code == 404
    assert client.get(f"/menu/location/{lid}/items", headers=hb).json() == []


def test_importer_rejects_foreign_location(client, org_a, org_b):
    loc_a = make_location(client, org_a)
    from app.database import SessionLocal
    from app.routers.importer import _import_item_sales
    loc_b = make_location(client, org_b)
    df = pd.DataFrame({"d": ["2026-11-01"], "i": ["Taco"], "q": [5], "l": [loc_a["id"]]})
    db = SessionLocal()
    try:
        n, skipped, errors = _import_item_sales(
            df, {"date": "d", "menu_item": "i", "quantity": "q", "location_id": "l"},
            org_b["org_id"], loc_b["id"], db, None)
        db.rollback()
    finally:
        db.close()
    assert n == 0 and "does not belong" in errors[0]
