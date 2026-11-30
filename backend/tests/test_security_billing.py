"""Sessions, RBAC, entitlements, billing, ROI, HQ, stock, privacy, POS and hardening."""
import hashlib
import hmac
import json
import time
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from tests.conftest import register
from tests.test_core import make_location


def _db():
    from app.database import SessionLocal
    return SessionLocal()


def _login(client, email, pw="Passw0rdOK"):
    r = client.post("/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


# ---- Sessions ---------------------------------------------------------------

def test_refresh_rotation_and_reuse_detection(client, org_a):
    first = _login(client, org_a["email"])
    r1 = client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert r1.status_code == 200
    new = r1.json()
    assert new["refresh_token"] != first["refresh_token"]
    assert client.get("/auth/me", headers=_h(new["access_token"])).status_code == 200
    # Replaying the already-used refresh token is treated as theft: every session dies
    assert client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 401
    assert client.get("/auth/me", headers=_h(new["access_token"])).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": new["refresh_token"]}).status_code == 401


def test_password_change_revokes_other_sessions(client):
    org = register(client, "Rev Co")
    other = _login(client, org["email"])
    res = client.post("/auth/change-password", json={"current_password": "Passw0rdOK", "new_password": "NewPassw0rd2"},
                      headers=_h(other["access_token"]))
    assert res.status_code == 200
    assert client.get("/auth/me", headers=org["headers"]).status_code == 401          # old token revoked
    assert client.get("/auth/me", headers=_h(res.json()["access_token"])).status_code == 200


def test_logout_all(client):
    org = register(client, "Logout Co")
    assert client.post("/auth/logout-all", headers=org["headers"]).status_code == 200
    assert client.get("/auth/me", headers=org["headers"]).status_code == 401


def test_email_verification(client):
    res = client.post("/auth/signup", json={"email": "verify-me@example.com", "password": "Passw0rdOK",
                                            "full_name": "Val Verify", "business_name": "Verify Co"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["email_verified"] is False and body["dev_verification_token"]
    assert client.post("/auth/verify-email", json={"token": "nope"}).status_code == 400
    assert client.post("/auth/verify-email", json={"token": body["dev_verification_token"]}).status_code == 200
    me = client.get("/auth/me", headers=_h(body["access_token"])).json()
    assert me["email_verified"] is True


# ---- Roles, invitations, location access -----------------------------------

def test_invite_flow_and_location_restriction(client):
    owner = register(client, "Multi Store")
    l1, l2 = make_location(client, owner, "North"), make_location(client, owner, "South")
    inv = client.post(f"/organizations/{owner['org_id']}/users",
                      json={"email": "mgr-north@example.com", "full_name": "North Mgr", "role": "manager",
                            "location_ids": [l1["id"]]}, headers=owner["headers"])
    assert inv.status_code == 200, inv.text
    token = inv.json()["dev_invite_token"]
    acc = client.post("/auth/accept-invite", json={"token": token, "new_password": "MgrPassw0rd"})
    assert acc.status_code == 200
    mh = _h(acc.json()["access_token"])
    locs = client.get(f"/organizations/{owner['org_id']}/locations", headers=mh).json()
    assert [l["id"] for l in locs] == [l1["id"]]
    assert client.get(f"/prep/plan?location_id={l2['id']}", headers=mh).status_code == 404
    assert client.get(f"/prep/plan?location_id={l1['id']}", headers=mh).status_code == 200
    assert client.post("/waste/", json={"location_id": l2["id"], "item_name": "x", "waste_lbs": 1, "reason": "other"},
                       headers=mh).status_code == 404
    # invite token is single-use
    assert client.post("/auth/accept-invite", json={"token": token, "new_password": "Other1Pass"}).status_code == 400


def test_admin_cannot_escalate(client):
    owner = register(client, "Escalation Co")
    inv = client.post(f"/organizations/{owner['org_id']}/users",
                      json={"email": "admin-x@example.com", "full_name": "A", "role": "admin"}, headers=owner["headers"]).json()
    ah = _h(client.post("/auth/accept-invite", json={"token": inv["dev_invite_token"], "new_password": "AdminPassw0rd"}).json()["access_token"])
    r = client.post(f"/organizations/{owner['org_id']}/users",
                    json={"email": "owner-y@example.com", "full_name": "O", "role": "owner"}, headers=ah)
    assert r.status_code == 403
    staff = client.post(f"/organizations/{owner['org_id']}/users",
                        json={"email": "staff-y@example.com", "full_name": "S", "role": "staff"}, headers=ah)
    assert staff.status_code == 200 and staff.json()["role"] == "kitchen_staff"
    assert client.put(f"/organizations/{owner['org_id']}/users/{staff.json()['id']}/role?new_role=admin",
                      headers=ah).status_code == 403


def test_staff_cannot_manage(client):
    owner = register(client, "Staff Co")
    loc = make_location(client, owner)
    inv = client.post(f"/organizations/{owner['org_id']}/users",
                      json={"email": "line-cook@example.com", "full_name": "Cook", "role": "staff"}, headers=owner["headers"]).json()
    sh = _h(client.post("/auth/accept-invite", json={"token": inv["dev_invite_token"], "new_password": "CookPassw0rd"}).json()["access_token"])
    assert client.post("/forecast/generate", json={"location_id": loc["id"]}, headers=sh).status_code == 403
    assert client.get(f"/organizations/{owner['org_id']}/users", headers=sh).status_code == 403
    assert client.get("/privacy/export", headers=sh).status_code == 403
    # but can log waste for the kitchen
    assert client.post("/waste/", json={"location_id": loc["id"], "item_name": "Fries", "waste_lbs": 1, "reason": "overproduction"},
                       headers=sh).status_code == 200


# ---- Entitlements -----------------------------------------------------------

def _set_sub(org_id, **kw):
    from app.models.db_models import Subscription
    db = _db()
    try:
        s = db.query(Subscription).filter(Subscription.organization_id == org_id).first()
        for k, v in kw.items():
            setattr(s, k, v)
        db.commit()
    finally:
        db.close()


def test_expired_trial_blocks_features(client):
    from app.models.db_models import SubscriptionStatus
    org = register(client, "Expired Co")
    loc = make_location(client, org)
    _set_sub(org["org_id"], trial_end_date=datetime.now(timezone.utc) - timedelta(days=1), status=SubscriptionStatus.TRIAL)
    assert client.post("/forecast/generate", json={"location_id": loc["id"]}, headers=org["headers"]).status_code == 402
    assert client.get(f"/purchasing/recommendations?location_id={loc['id']}", headers=org["headers"]).status_code == 402
    assert client.post(f"/organizations/{org['org_id']}/locations", json={"name": "x"}, headers=org["headers"]).status_code == 402
    # reading existing data still works
    assert client.get(f"/forecast?location_id={loc['id']}", headers=org["headers"]).status_code == 200


def test_starter_plan_limits(client):
    from app.models.db_models import SubscriptionStatus
    org = register(client, "Starter Co")
    make_location(client, org)
    _set_sub(org["org_id"], status=SubscriptionStatus.ACTIVE, plan_code="starter", quantity=1)
    assert client.post(f"/organizations/{org['org_id']}/locations", json={"name": "2nd"}, headers=org["headers"]).status_code == 402
    assert client.get("/hq/overview", headers=org["headers"]).status_code == 402     # Growth feature
    st = client.get("/billing/status", headers=org["headers"]).json()
    assert st["plan_code"] == "starter" and "multi_location_dashboard" not in st["features"]


def test_pilot_mode_never_marks_paid(client):
    org = register(client, "Pilot Co")
    assert client.post("/billing/payment-requests", json={"plan_code": "growth"}, headers=org["headers"]).status_code == 409
    plans = client.get("/subscriptions/plans").json()
    plan = next(p for p in plans if p["name"] == "Growth")
    up = client.post("/subscriptions/upgrade", json={"plan_id": plan["id"]}, headers=org["headers"]).json()
    assert up["status"] == "trial"
    assert client.get("/billing/status", headers=org["headers"]).json()["state"] == "trial"
    assert client.post("/payments/create-order", json={}, headers=org["headers"]).status_code == 410
    catalog = client.get("/billing/plans").json()
    prices = {p["code"]: p["price_per_location_month_usd"] for p in catalog["plans"]}
    assert prices == {"starter": 49.0, "growth": 99.0, "enterprise": None}


# ---- PayPal with manual confirmation -----------------------------------------

ADMIN_EMAIL = "staff@foodsavo.com"


@pytest.fixture()
def paypal_on(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "PAYPAL_ME_HANDLE", "foodsavo")
    monkeypatch.setattr(settings, "PAYPAL_EMAIL", "billing@foodsavo.com")
    monkeypatch.setattr(settings, "PLATFORM_ADMIN_EMAILS", ADMIN_EMAIL)


def _admin_headers(client):
    r = client.post("/auth/login", json={"email": ADMIN_EMAIL, "password": "StaffPassw0rd"})
    if r.status_code != 200:
        r = client.post("/auth/signup", json={"email": ADMIN_EMAIL, "password": "StaffPassw0rd",
                                              "full_name": "FoodSavo Staff", "business_name": "FoodSavo HQ"})
    return _h(r.json()["access_token"])


def test_paypal_full_flow(client, paypal_on):
    org = register(client, "PayPal Co")
    h = org["headers"]
    for n in ("A", "B", "C"):
        make_location(client, org, n)
    admin = _admin_headers(client)

    catalog = client.get("/billing/plans").json()
    assert catalog["pilot_mode"] is False and catalog["payment_method"]["provider"] == "paypal"

    # Amount is computed on the server from plan × locations (client can't lower it)
    req = client.post("/billing/payment-requests", json={"plan_code": "growth", "interval": "month", "locations": 1},
                      headers=h).json()
    assert req["locations"] == 3 and req["amount_usd"] == 297.0
    assert req["paypal_url"] == "https://paypal.me/foodsavo/297.00USD"
    assert req["reference"].startswith(f"FS-{org['org_id']:04d}-")

    # Customer reports payment; staff sees it; customer still not paid
    bad = client.post(f"/billing/payment-requests/{req['id']}/submit", json={"paypal_transaction_id": "abc"}, headers=h)
    assert bad.status_code == 400
    sub = client.post(f"/billing/payment-requests/{req['id']}/submit",
                      json={"paypal_transaction_id": "8ab12345cd6789012", "payer_email": "owner@paypalco.com"}, headers=h)
    assert sub.status_code == 200 and sub.json()["status"] == "submitted"
    assert sub.json()["paypal_transaction_id"] == "8AB12345CD6789012"
    assert client.get("/billing/status", headers=h).json()["state"] == "trial"
    assert client.post("/billing/payment-requests", json={"plan_code": "starter"}, headers=h).status_code == 409

    # Customers can't reach the admin queue or confirm their own payment
    assert client.get("/billing/admin/payment-requests", headers=h).status_code == 404
    assert client.post(f"/billing/admin/payment-requests/{req['id']}/confirm", json={}, headers=h).status_code == 404

    queue = client.get("/billing/admin/payment-requests", headers=admin).json()
    assert any(q["reference"] == req["reference"] and q["organization_name"] == "PayPal Co" for q in queue)

    # Amount mismatch needs explicit override
    mis = client.post(f"/billing/admin/payment-requests/{req['id']}/confirm", json={"amount_received_usd": 290},
                      headers=admin)
    assert mis.status_code == 400
    ok = client.post(f"/billing/admin/payment-requests/{req['id']}/confirm", json={"amount_received_usd": 297},
                     headers=admin)
    assert ok.status_code == 200 and ok.json()["status"] == "confirmed"
    st = client.get("/billing/status", headers=h).json()
    assert st["state"] == "active" and st["plan_code"] == "growth" and st["max_locations"] == 3
    first_end = datetime.fromisoformat(st["current_period_end"].replace("Z", "+00:00"))
    assert client.get("/hq/overview", headers=h).status_code == 200
    hist = client.get("/billing/history", headers=h).json()
    assert len(hist) == 1 and hist[0]["amount_usd"] == 297.0 and hist[0]["gateway"] == "paypal"
    # Confirming twice is refused
    assert client.post(f"/billing/admin/payment-requests/{req['id']}/confirm", json={}, headers=admin).status_code == 409

    # Renewal on the same terms extends from the current period end, not from today
    r2 = client.post("/billing/payment-requests", json={"plan_code": "growth", "interval": "month"}, headers=h).json()
    # Reusing the same PayPal transaction ID is blocked
    assert client.post(f"/billing/payment-requests/{r2['id']}/submit",
                       json={"paypal_transaction_id": "8AB12345CD6789012"}, headers=h).status_code == 409
    # Staff can confirm before the customer submits, using the ID they see in PayPal
    client.post(f"/billing/admin/payment-requests/{r2['id']}/confirm",
                json={"paypal_transaction_id": "9ZZ12345CD6789012"}, headers=admin)
    st2 = client.get("/billing/status", headers=h).json()
    second_end = datetime.fromisoformat(st2["current_period_end"].replace("Z", "+00:00"))
    assert (second_end - first_end).days in (28, 29, 30, 31)

    # Reject flow
    r3 = client.post("/billing/payment-requests", json={"plan_code": "growth", "interval": "year"}, headers=h).json()
    assert r3["amount_usd"] == 2970.0
    client.post(f"/billing/payment-requests/{r3['id']}/submit", json={"paypal_transaction_id": "1QQ12345CD6789012"}, headers=h)
    rej = client.post(f"/billing/admin/payment-requests/{r3['id']}/reject", json={"reason": "No matching PayPal payment"},
                      headers=admin)
    assert rej.status_code == 200
    mine = {x["id"]: x for x in client.get("/billing/payment-requests", headers=h).json()}
    assert mine[r3["id"]]["status"] == "rejected" and mine[r3["id"]]["review_note"] == "No matching PayPal payment"
    assert client.get("/billing/status", headers=h).json()["plan_code"] == "growth"   # unaffected


def test_paid_period_expiry_grace_and_cancel(client, paypal_on):
    from app.models.db_models import SubscriptionStatus
    org = register(client, "Grace Co")
    loc = make_location(client, org)
    h = org["headers"]
    now = datetime.now(timezone.utc)
    _set_sub(org["org_id"], status=SubscriptionStatus.ACTIVE, plan_code="growth", quantity=1,
             billing_interval="month", current_period_end=now - timedelta(days=2))
    st = client.get("/billing/status", headers=h).json()
    assert st["state"] == "past_due" and st["grace_ends"]
    assert client.post("/forecast/generate", json={"location_id": loc["id"]}, headers=h).status_code != 402
    _set_sub(org["org_id"], current_period_end=now - timedelta(days=8))
    assert client.get("/billing/status", headers=h).json()["state"] == "expired"
    assert client.post("/forecast/generate", json={"location_id": loc["id"]}, headers=h).status_code == 402

    # Cancel = keep access until period end, then no grace
    _set_sub(org["org_id"], current_period_end=now + timedelta(days=10))
    assert client.post("/billing/cancel", headers=h).status_code == 200
    assert client.get("/billing/status", headers=h).json()["state"] == "cancelling"
    _set_sub(org["org_id"], current_period_end=now - timedelta(hours=1))
    assert client.get("/billing/status", headers=h).json()["state"] == "expired"


def test_payment_requests_isolated(client, paypal_on, org_b):
    org = register(client, "Iso Pay Co")
    r = client.post("/billing/payment-requests", json={"plan_code": "starter"}, headers=org["headers"]).json()
    assert client.post(f"/billing/payment-requests/{r['id']}/submit",
                       json={"paypal_transaction_id": "5AB12345CD6789012"}, headers=org_b["headers"]).status_code == 404
    assert client.post(f"/billing/payment-requests/{r['id']}/cancel", headers=org_b["headers"]).status_code == 404
    assert all(x["id"] != r["id"] for x in client.get("/billing/payment-requests", headers=org_b["headers"]).json())


def test_only_owner_admin_can_request_payment(client, paypal_on):
    owner = register(client, "Role Pay Co")
    inv = client.post(f"/organizations/{owner['org_id']}/users",
                      json={"email": "mgr-pay@example.com", "full_name": "Mgr", "role": "manager"}, headers=owner["headers"]).json()
    mh = _h(client.post("/auth/accept-invite", json={"token": inv["dev_invite_token"], "new_password": "MgrPassw0rd"}).json()["access_token"])
    assert client.post("/billing/payment-requests", json={"plan_code": "starter"}, headers=mh).status_code == 403


# ---- ROI --------------------------------------------------------------------

def _waste(client, org, loc_id, d, lbs, cost, reason="overproduction"):
    r = client.post("/waste/", json={"location_id": loc_id, "item_name": "Chicken", "waste_lbs": lbs,
                                     "waste_cost": cost, "reason": reason, "waste_date": d.isoformat()},
                    headers=org["headers"])
    assert r.status_code == 200, r.text


def test_roi_verified_vs_estimated(client):
    org = register(client, "ROI Co")
    loc = make_location(client, org)
    today = date.today()
    base_start, base_end = today - timedelta(days=59), today - timedelta(days=30)
    for i in range(30):
        _waste(client, org, loc["id"], base_start + timedelta(days=i), 10, 30.0)      # $30/day baseline
    for i in range(30):
        _waste(client, org, loc["id"], today - timedelta(days=29 - i), 6, 18.0)       # $18/day now
    est = client.get(f"/roi/summary?location_id={loc['id']}", headers=org["headers"]).json()
    assert est["estimated_savings_usd"] == pytest.approx(360.0)
    assert est["verified_savings_usd"] is None and est["baseline_source"] == "previous_period"

    assert client.post("/roi/baseline", json={"location_id": loc["id"], "start_date": base_start.isoformat(),
                                              "end_date": base_end.isoformat()}, headers=org["headers"]).status_code == 200
    ver = client.get(f"/roi/summary?location_id={loc['id']}", headers=org["headers"]).json()
    assert ver["verified_savings_usd"] == pytest.approx(360.0)
    assert ver["addressable_waste_usd"] == pytest.approx(540.0)
    assert ver["subscription_cost_usd"] == 0 and ver["roi_pct"] is None      # trial: no subscription cost
    assert ver["net_benefit_usd"] == pytest.approx(360.0)

    from app.models.db_models import SubscriptionStatus
    _set_sub(org["org_id"], status=SubscriptionStatus.ACTIVE, plan_code="starter", quantity=1, billing_interval="month")
    paid = client.get(f"/roi/summary?location_id={loc['id']}", headers=org["headers"]).json()
    sub = paid["subscription_cost_usd"]
    assert sub == pytest.approx(49 * 30 / 30.4375, abs=0.01)
    assert paid["net_benefit_usd"] == pytest.approx(360 - sub, abs=0.01)
    assert paid["roi_pct"] == pytest.approx((360 - sub) / sub * 100, abs=0.1)


def test_roi_uncosted_waste_is_not_verified(client):
    org = register(client, "Uncosted Co")
    loc = make_location(client, org)
    today = date.today()
    bs = today - timedelta(days=59)
    for i in range(30):
        _waste(client, org, loc["id"], bs + timedelta(days=i), 10, None)
        _waste(client, org, loc["id"], today - timedelta(days=i), 5, None)
    client.post("/roi/baseline", json={"location_id": loc["id"], "start_date": bs.isoformat(),
                                       "end_date": (bs + timedelta(days=29)).isoformat()}, headers=org["headers"])
    r = client.get(f"/roi/summary?location_id={loc['id']}", headers=org["headers"]).json()
    assert r["estimated_savings_usd"] > 0 and r["verified_savings_usd"] is None
    assert any("actual costs" in n for n in r["notes"])


# ---- HQ & stock -------------------------------------------------------------

def test_hq_overview_and_isolation(client, org_b):
    org = register(client, "HQ Co")
    a, b = make_location(client, org, "Austin"), make_location(client, org, "Dallas")
    h = org["headers"]
    # The store's "today" is in its own time zone (America/Chicago), not the machine's
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo("America/Chicago")).date()
    client.post("/sales/items", json={"location_id": a["id"], "rows": [
        {"sale_date": today.isoformat(), "menu_item_name": "Burger", "quantity": 100, "revenue": 1000}]}, headers=h)
    client.post("/sales/items", json={"location_id": b["id"], "rows": [
        {"sale_date": today.isoformat(), "menu_item_name": "Burger", "quantity": 50, "revenue": 500}]}, headers=h)
    _waste(client, org, a["id"], today, 5, 40.0)
    ov = client.get("/hq/overview", headers=h).json()
    assert ov["totals"]["locations"] == 2 and ov["totals"]["sales_usd"] == 1500
    assert ov["totals"]["waste_cost_usd"] == 40 and ov["totals"]["waste_pct_of_sales"] == pytest.approx(2.67, abs=0.01)
    austin = next(r for r in ov["locations"] if r["name"] == "Austin")
    assert austin["waste_pct_of_sales"] == 4.0
    dallas = next(r for r in ov["locations"] if r["name"] == "Dallas")
    assert dallas["waste_cost_usd"] is None                      # no records ≠ $0 of waste
    csv_r = client.get("/hq/overview.csv", headers=h)
    assert csv_r.status_code == 200 and "Austin" in csv_r.text
    other = client.get("/hq/overview", headers=org_b["headers"]).json()
    assert all(r["name"] not in ("Austin", "Dallas") for r in other["locations"])
    assert client.get(f"/hq/store/{a['id']}", headers=org_b["headers"]).status_code == 404
    store = client.get(f"/hq/store/{a['id']}", headers=h).json()
    assert store["today_sales"]["units"] == 100 and any(x["type"] == "forecast" for x in store["actions"])


def test_stock_movements(client, org_b):
    org = register(client, "Stock Co")
    loc = make_location(client, org)
    h = org["headers"]
    ing = client.post("/menu/ingredients", json={"name": "Beef", "unit": "lb", "unit_cost": 4.0}, headers=h).json()

    def mv(t, q, **kw):
        r = client.post("/stock/movements", json={"location_id": loc["id"], "ingredient_id": ing["id"],
                                                  "movement_type": t, "quantity": q, **kw}, headers=h)
        assert r.status_code == 200, r.text
        return r.json()

    assert mv("purchase", 40, unit_cost=4.5, supplier="Sysco",
              expires_on=(date.today() + timedelta(days=2)).isoformat())["current_stock"] == 40
    assert mv("usage", 12)["current_stock"] == 28
    assert mv("waste", 3)["current_stock"] == 25
    assert mv("count", 22)["current_stock"] == 22
    assert mv("adjustment", -2)["current_stock"] == 20
    val = client.get(f"/stock/valuation?location_id={loc['id']}", headers=h).json()
    assert val["total_value_usd"] == 90.0                       # 20 lb × latest purchase price $4.50
    alerts = client.get(f"/stock/alerts?location_id={loc['id']}", headers=h).json()
    assert alerts["expiring"] and alerts["expiring"][0]["ingredient"] == "Beef"
    spend = client.get("/stock/purchases/summary", headers=h).json()
    assert spend["total_usd"] == 180.0 and spend["by_supplier"][0]["supplier"] == "Sysco"
    assert client.post("/stock/movements", json={"location_id": loc["id"], "ingredient_id": ing["id"],
                                                 "movement_type": "purchase", "quantity": 1},
                       headers=org_b["headers"]).status_code == 404
    assert client.get(f"/stock/valuation?location_id={loc['id']}", headers=org_b["headers"]).status_code == 404


# ---- Privacy ----------------------------------------------------------------

def test_export_and_delete_account(client, org_b):
    org = register(client, "Delete Me LLC")
    loc = make_location(client, org)
    _waste(client, org, loc["id"], date.today(), 2, 5.0)
    exp = client.get("/privacy/export", headers=org["headers"])
    assert exp.status_code == 200
    data = exp.json()
    assert data["organization"]["name"] == "Delete Me LLC"
    assert "password_hash" not in data["users"][0]
    assert len(data["waste_records"]) == 1
    assert client.post("/privacy/delete-account", json={"password": "Passw0rdOK", "confirm_business_name": "wrong"},
                       headers=org["headers"]).status_code == 400
    assert client.post("/privacy/delete-account", json={"password": "bad", "confirm_business_name": "Delete Me LLC"},
                       headers=org["headers"]).status_code == 403
    before_b = client.get("/waste/", headers=org_b["headers"]).json()
    r = client.post("/privacy/delete-account", json={"password": "Passw0rdOK", "confirm_business_name": "Delete Me LLC"},
                    headers=org["headers"])
    assert r.status_code == 200
    assert client.post("/auth/login", json={"email": org["email"], "password": "Passw0rdOK"}).status_code == 401
    from app.models.db_models import Organization, WasteRecord
    db = _db()
    try:
        assert db.query(Organization).filter(Organization.id == org["org_id"]).first() is None
        assert db.query(WasteRecord).filter(WasteRecord.organization_id == org["org_id"]).count() == 0
    finally:
        db.close()
    assert client.get("/waste/", headers=org_b["headers"]).json() == before_b   # other org untouched


# ---- Square connector -------------------------------------------------------

def _square_transport(calls):
    def handler(req: httpx.Request):
        calls.append(req.url.path)
        if req.url.path == "/v2/orders/search":
            body = json.loads(req.content)
            if calls.count("/v2/orders/search") == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            if not body.get("cursor"):
                return httpx.Response(200, json={"cursor": "p2", "orders": [
                    {"closed_at": "2026-11-10T17:30:00Z", "line_items": [   # 11:30 Chicago → lunch
                        {"name": "Chicken Burger", "quantity": "2", "total_money": {"amount": 2598}},
                        {"name": "", "quantity": "1", "total_money": {"amount": 500}}]}]})
            return httpx.Response(200, json={"orders": [
                {"closed_at": "2026-11-11T01:15:00Z", "line_items": [       # 19:15 Chicago, Nov 10 → dinner
                    {"name": "Chicken Burger", "quantity": "3", "total_money": {"amount": 3897}}]}]})
        if req.url.path == "/v2/locations":
            return httpx.Response(200, json={"locations": [{"id": "SQLOC", "status": "ACTIVE"}]})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_square_sync_paginates_retries_and_dedups(client, monkeypatch):
    from cryptography.fernet import Fernet
    from app.config import settings
    from app.integrations import square
    from app.routers import pos_integrations as pos
    monkeypatch.setattr(settings, "POS_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(square.time, "sleep", lambda s: None)
    org = register(client, "Square Co")
    loc = make_location(client, org)                 # America/Chicago
    db = _db()
    try:
        conn = pos.POSConnection(organization_id=org["org_id"], location_id=loc["id"], provider="square",
                                 api_key=pos.encrypt("sq-access"), pos_location_id="SQLOC", status="connected")
        db.add(conn)
        db.commit()
        calls = []
        now = datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc)
        res = pos.run_square_sync(db, conn, None, transport=_square_transport(calls), now=now)
        assert res["orders"] == 2 and res["skipped_line_items"] == 1
        assert calls.count("/v2/orders/search") == 3                  # 429 retry + 2 pages
        from app.models.db_models import ItemSale
        rows = db.query(ItemSale).filter(ItemSale.location_id == loc["id"]).order_by(ItemSale.daypart).all()
        assert [(r.sale_date.isoformat(), r.daypart, r.quantity, r.revenue) for r in rows] == [
            ("2026-11-10", "dinner", 3.0, 38.97), ("2026-11-10", "lunch", 2.0, 25.98)]
        # Re-sync over the same window replaces rather than duplicates
        calls.clear()
        pos.run_square_sync(db, conn, None, transport=_square_transport(calls), now=now + timedelta(hours=1))
        assert db.query(ItemSale).filter(ItemSale.location_id == loc["id"]).count() == 2
        logs = client.get(f"/pos-integrations/{conn.id}/logs", headers=org["headers"]).json()
        assert len(logs) == 2 and logs[0]["status"] == "completed"
    finally:
        db.close()


def test_pos_providers_honest_state(client, org_a):
    prov = {p["provider"]: p for p in client.get("/pos-integrations/providers", headers=org_a["headers"]).json()}
    assert prov["square"]["status"] == "not_configured"
    assert prov["toast"]["status"] == "unavailable" and prov["clover"]["status"] == "unavailable"
    loc = make_location(client, org_a)
    assert client.get(f"/pos-integrations/square/authorize?location_id={loc['id']}", headers=org_a["headers"]).status_code == 503


def test_square_callback_rejects_forged_state(client):
    r = client.get("/pos-integrations/square/callback?code=x&state=forged", follow_redirects=False)
    assert r.status_code == 302 and "error=square_state" in r.headers["location"]


# ---- Hardening ----------------------------------------------------------------

def test_upload_validation(client, org_a):
    h = org_a["headers"]
    bad_xlsx = client.post("/importer/preview", data={"import_type": "csv_item_sales"},
                           files={"file": ("x.xlsx", b"not a zip", "application/octet-stream")}, headers=h)
    assert bad_xlsx.status_code == 400
    exe = client.post("/importer/preview", data={"import_type": "csv_item_sales"},
                      files={"file": ("x.exe", b"MZ....", "application/octet-stream")}, headers=h)
    assert exe.status_code == 400
    from app.config import settings
    big = b"a,b\n" + b"1,2\n" * (settings.MAX_UPLOAD_MB * 1024 * 1024 // 4 + 10)
    assert client.post("/importer/preview", data={"import_type": "csv_item_sales"},
                       files={"file": ("big.csv", big, "text/csv")}, headers=h).status_code == 413


def test_importer_cannot_use_other_orgs_upload(client, org_a, org_b):
    key = f"imports/pending/org-{org_a['org_id']}/csv_item_sales/x.csv"
    r = client.post("/importer/confirm", json={"upload_key": key, "import_type": "csv_item_sales",
                                               "mapping": {"date": "d", "menu_item": "m", "quantity": "q"}},
                    headers=org_b["headers"])
    assert r.status_code == 404


def test_platform_only_endpoints_hidden(client, org_a):
    assert client.get("/leads/", headers=org_a["headers"]).status_code == 404
    assert client.get("/subscriptions/admin/metrics", headers=org_a["headers"]).status_code == 404


def test_cors_rejects_untrusted_hosts(client):
    from app.main import is_origin_allowed
    assert is_origin_allowed("https://foodsavo.com")
    assert is_origin_allowed("https://app.foodsavo.com")
    assert not is_origin_allowed("https://evil.vercel.app")
    assert not is_origin_allowed("https://foodsavo.com.evil.net")
    pre = client.options("/auth/me", headers={"Origin": "https://evil.vercel.app", "Access-Control-Request-Method": "GET"})
    assert pre.headers.get("access-control-allow-origin") is None


def test_internal_errors_not_leaked(client):
    from app.main import app as fastapi_app

    @fastapi_app.get("/__boom")
    def boom():
        raise RuntimeError("secret internal detail")
    r = TestClientNoRaise().get("/__boom")
    assert r.status_code == 500 and "secret internal detail" not in r.text


def TestClientNoRaise():
    from fastapi.testclient import TestClient
    from app.main import app as fastapi_app
    return TestClient(fastapi_app, raise_server_exceptions=False)


def test_production_refuses_default_jwt_secret():
    import subprocess, sys, os
    env = dict(os.environ, ENVIRONMENT="production", JWT_SECRET="dev-secret-key-change-in-production-min-32-chars")
    r = subprocess.run([sys.executable, "-c", "import app.config"], env=env, capture_output=True, text=True,
                       cwd=os.path.dirname(os.path.dirname(__file__)))
    assert r.returncode != 0 and "JWT_SECRET must be set" in r.stderr
