"""
Billing with PayPal and manual confirmation by FoodSavo staff.

Customer
  GET  /billing/plans                           plan catalog + how to pay (public)
  GET  /billing/status                          current plan, period end, grace, open request
  POST /billing/payment-requests                choose plan → server computes amount, returns reference + PayPal link
  GET  /billing/payment-requests                this organization's requests
  POST /billing/payment-requests/{id}/submit    "I've paid": PayPal transaction ID
  POST /billing/payment-requests/{id}/cancel
  POST /billing/cancel | /billing/resume        stop / restart renewal at period end
  GET  /billing/history                         confirmed payments

FoodSavo staff (PLATFORM_ADMIN_EMAILS)
  GET  /billing/admin/payment-requests          review queue
  POST /billing/admin/payment-requests/{id}/confirm
  POST /billing/admin/payment-requests/{id}/reject
  GET  /billing/admin/accounts                  paid accounts, renewals due, past due

Nothing is ever marked paid except by a staff confirmation. Nothing renews automatically.
Pilot mode: when neither PAYPAL_ME_HANDLE nor PAYPAL_EMAIL is set, accounts stay on their trial.
"""
import calendar
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.access import PLANS, plan_state, platform_admin
from app.config import settings
from app.database import get_db
from app.emailer import link, send_email
from app.markets import format_money, market_info, org_market, plan_price_minor
from app.middleware import CurrentUser, RoleRequired
from app.models.db_models import (
    AuditLog, Location, Organization, Payment, PaymentRequest, Subscription, SubscriptionStatus, User,
)

router = APIRouter(prefix="/billing", tags=["billing"])
logger = logging.getLogger("uvicorn.error")

OPEN_STATUSES = ("awaiting_payment", "submitted")
REF_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # no 0/O/1/I/L confusion
TXN_RE = re.compile(r"^[A-Z0-9]{10,25}$")     # PayPal transaction ID
UTR_RE = re.compile(r"^[0-9]{12}$")           # UPI reference (UTR / RRN) shown in every UPI app


def _now():
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _handle() -> str:
    return re.sub(r"[^A-Za-z0-9]", "", settings.PAYPAL_ME_HANDLE or "")


def pilot_mode(market: str = "US") -> bool:
    """No way to take payment is configured for this market yet, so accounts stay on their trial."""
    if market == "IN":
        return not settings.UPI_VPA
    return not (_handle() or settings.PAYPAL_EMAIL)


def method_for(market: str) -> str:
    return "upi" if market == "IN" else "paypal"


def paypal_link(amount_cents: int) -> Optional[str]:
    h = _handle()
    return f"https://paypal.me/{h}/{amount_cents / 100:.2f}USD" if h else None


def upi_link(amount_paise: int, reference: str) -> Optional[str]:
    """UPI deep link: opens the customer's UPI app with payee, amount and our reference filled in."""
    if not settings.UPI_VPA:
        return None
    from urllib.parse import urlencode
    q = urlencode({"pa": settings.UPI_VPA, "pn": settings.UPI_PAYEE_NAME or "FoodSavo",
                   "am": f"{amount_paise / 100:.2f}", "cu": "INR", "tn": reference})
    return f"upi://pay?{q}"


def add_months(dt: datetime, months: int) -> datetime:
    m = dt.month - 1 + months
    y, m = dt.year + m // 12, m % 12 + 1
    return dt.replace(year=y, month=m, day=min(dt.day, calendar.monthrange(y, m)[1]))


def price_cents(plan_code: str, interval: str, quantity: int, market: str = "US") -> int:
    """Total in cents (US) or paise (India). Always computed here, never taken from the client."""
    unit = plan_price_minor(market, plan_code, interval)
    if unit is None:
        raise HTTPException(status_code=400, detail="This plan has custom pricing. Contact sales@foodsavo.com.")
    return unit * quantity


def _expire_stale(db: Session, org_id: Optional[int] = None) -> None:
    q = db.query(PaymentRequest).filter(PaymentRequest.status == "awaiting_payment",
                                        PaymentRequest.expires_at < _now())
    if org_id:
        q = q.filter(PaymentRequest.organization_id == org_id)
    if q.update({"status": "expired"}, synchronize_session=False):
        db.commit()


def _req_out(r: PaymentRequest, include_org: bool = False, db: Optional[Session] = None) -> dict:
    out = {
        "id": r.id, "reference": r.reference, "plan_code": r.plan_code, "interval": r.billing_interval,
        "locations": r.quantity, "amount": r.amount_cents / 100, "currency": r.currency or "USD",
        # Kept for existing US clients; only present when the amount really is in dollars
        "amount_usd": r.amount_cents / 100 if (r.currency or "USD") == "USD" else None,
        "method": r.method or "paypal", "status": r.status,
        "transaction_id": r.paypal_transaction_id, "paypal_transaction_id": r.paypal_transaction_id,
        "payer_email": r.payer_email,
        "customer_note": r.customer_note, "review_note": r.review_note, "created_at": r.created_at,
        "submitted_at": r.submitted_at, "reviewed_at": r.reviewed_at, "expires_at": r.expires_at,
        "period_start": r.period_start, "period_end": r.period_end,
        "paypal_url": paypal_link(r.amount_cents) if r.status in OPEN_STATUSES and (r.method or "paypal") == "paypal" else None,
        "upi_url": upi_link(r.amount_cents, r.reference) if r.status in OPEN_STATUSES and r.method == "upi" else None,
        "upi_id": settings.UPI_VPA or None if r.method == "upi" else None,
    }
    if include_org and db is not None:
        org = db.query(Organization).filter(Organization.id == r.organization_id).first()
        user = db.query(User).filter(User.id == r.created_by_user_id).first()
        out.update(organization_id=r.organization_id, organization_name=org.name if org else None,
                   requested_by=user.email if user else None)
    return out


def _notify_admins(subject: str, body: str) -> None:
    for email in settings.platform_admin_emails:
        send_email(email, subject, body)


def _notify_customer(db: Session, r: PaymentRequest, subject: str, body: str) -> None:
    recipients = {u.email for u in db.query(User).filter(User.organization_id == r.organization_id,
                                                          User.is_active.is_(True)).all()
                  if u.id == r.created_by_user_id or u.role.value == "owner"}
    for email in recipients:
        send_email(email, subject, body)


# ---------------------------------------------------------------------------
# Customer
# ---------------------------------------------------------------------------

@router.get("/plans")
def plans(market: str = "US"):
    """Public plan catalog. `market` is IN for the India page; a signed-in customer's own market is
    enforced server-side when they create a payment request."""
    market = "IN" if market.upper() == "IN" else "US"
    info = market_info(market)
    pilot = pilot_mode(market)
    if pilot:
        method = None
    elif market == "IN":
        method = {"provider": "upi", "upi_id": settings.UPI_VPA, "payee_name": settings.UPI_PAYEE_NAME,
                  "manual_confirmation": True}
    else:
        method = {"provider": "paypal", "paypal_me": f"https://paypal.me/{_handle()}" if _handle() else None,
                  "paypal_email": settings.PAYPAL_EMAIL or None, "manual_confirmation": True}

    def description(code, p):
        # POS sync (Square) is not offered in India, so the Indian catalog does not promise it
        if market == "IN" and code == "growth":
            return "Everything in Starter plus the franchise dashboard, regions and ROI reports."
        return p["description"]

    def per_location(code, interval):
        minor = plan_price_minor(market, code, interval)
        return None if minor is None else minor / 100

    return {
        "market": market, "currency": info["currency"], "symbol": info["symbol"],
        "pilot_mode": pilot, "trial_days": settings.TRIAL_DAYS, "payment_method": method,
        "plans": [{
            "code": code, "name": p["name"], "description": description(code, p),
            "price_per_location_month": per_location(code, "month"),
            "price_per_location_year": per_location(code, "year"),
            # Existing US clients read these; they are only filled for dollar prices
            "price_per_location_month_usd": per_location(code, "month") if market == "US" else None,
            "price_per_location_year_usd": per_location(code, "year") if market == "US" else None,
            "custom_pricing": per_location(code, "month") is None,
            "features": sorted(p["features"]),
        } for code, p in PLANS.items()],
    }


@router.get("/status")
def status(current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    _expire_stale(db, current_user.organization_id)
    st = plan_state(db, current_user.organization_id)
    sub = db.query(Subscription).filter(Subscription.organization_id == current_user.organization_id).first()
    market = org_market(db, current_user.organization_id)
    open_req = db.query(PaymentRequest).filter(PaymentRequest.organization_id == current_user.organization_id,
                                               PaymentRequest.status.in_(OPEN_STATUSES)) \
        .order_by(PaymentRequest.created_at.desc()).first()
    return {
        "market": market, "currency": market_info(market)["currency"], "symbol": market_info(market)["symbol"],
        "pilot_mode": pilot_mode(market),
        "state": st["state"], "plan_code": st["plan_code"], "features": sorted(st["features"]),
        "max_locations": st["max_locations"],
        "locations_in_use": db.query(Location).filter(Location.organization_id == current_user.organization_id).count(),
        "trial_end": sub.trial_end_date if sub else None,
        "billing_interval": sub.billing_interval if sub else None,
        "billed_locations": sub.quantity if sub else None,
        "current_period_end": sub.current_period_end if sub else None,
        "grace_ends": st.get("grace_ends"),
        "cancel_at_period_end": bool(sub.cancel_at_period_end) if sub else False,
        "open_request": _req_out(open_req) if open_req else None,
    }


class PaymentRequestIn(BaseModel):
    plan_code: str
    interval: str = Field(default="month", pattern="^(month|year)$")
    locations: Optional[int] = Field(default=None, ge=1, le=1000)


@router.post("/payment-requests")
def create_payment_request(req: PaymentRequestIn, current_user: User = Depends(RoleRequired("owner", "admin")),
                           db: Session = Depends(get_db)):
    org_id = current_user.organization_id
    market = org_market(db, org_id)
    info = market_info(market)
    if pilot_mode(market):
        raise HTTPException(status_code=409, detail="Billing is in pilot mode: no payment is required yet.")
    if req.plan_code == "enterprise":
        raise HTTPException(status_code=400, detail="Enterprise pricing is custom. Contact sales@foodsavo.com.")
    if req.plan_code not in PLANS:
        raise HTTPException(status_code=400, detail="Unknown plan")
    _expire_stale(db, org_id)
    if db.query(PaymentRequest).filter(PaymentRequest.organization_id == org_id,
                                       PaymentRequest.status == "submitted").first():
        raise HTTPException(status_code=409, detail="A payment is already waiting for confirmation. "
                                                    "We'll email you once it's checked.")
    in_use = db.query(Location).filter(Location.organization_id == org_id).count()
    qty = max(req.locations or in_use, in_use, 1)
    # Only one unpaid request at a time: replace any earlier one
    db.query(PaymentRequest).filter(PaymentRequest.organization_id == org_id,
                                    PaymentRequest.status == "awaiting_payment") \
        .update({"status": "cancelled"}, synchronize_session=False)
    while True:
        ref = f"FS-{org_id:04d}-" + "".join(secrets.choice(REF_ALPHABET) for _ in range(4))
        if not db.query(PaymentRequest).filter(PaymentRequest.reference == ref).first():
            break
    r = PaymentRequest(organization_id=org_id, created_by_user_id=current_user.id, reference=ref,
                       plan_code=req.plan_code, billing_interval=req.interval, quantity=qty,
                       amount_cents=price_cents(req.plan_code, req.interval, qty, market),
                       currency=info["currency"], method=method_for(market),
                       expires_at=_now() + timedelta(days=settings.PAYMENT_REQUEST_TTL_DAYS))
    db.add(r)
    db.add(AuditLog(organization_id=org_id, user_id=current_user.id, action="payment_request_created",
                    entity_type="PaymentRequest", changes=f"{ref} {req.plan_code}/{req.interval}/{qty}"))
    db.commit()
    db.refresh(r)
    if market == "IN":
        how = (f"Pay exactly {format_money(r.amount_cents / 100, 'INR')} by UPI to {settings.UPI_VPA} and put {ref} in the "
               "note or remark. Then enter the 12-digit UPI reference (UTR) from your payment receipt here so we can confirm it.")
    else:
        how = (f"Send exactly {format_money(r.amount_cents / 100, 'USD')} USD with PayPal and write {ref} in the "
               "note. Then enter the PayPal transaction ID here so we can confirm it.")
    return {**_req_out(r), "paypal_email": settings.PAYPAL_EMAIL or None, "instructions": how}


@router.get("/payment-requests")
def list_payment_requests(current_user: User = Depends(RoleRequired("owner", "admin")), db: Session = Depends(get_db)):
    _expire_stale(db, current_user.organization_id)
    rows = db.query(PaymentRequest).filter(PaymentRequest.organization_id == current_user.organization_id) \
        .order_by(PaymentRequest.created_at.desc()).limit(50).all()
    return [_req_out(r) for r in rows]


def _own_request(db: Session, user: User, request_id: int) -> PaymentRequest:
    r = db.query(PaymentRequest).filter(PaymentRequest.id == request_id,
                                        PaymentRequest.organization_id == user.organization_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Payment request not found")
    return r


def _clean_txn(raw: str, method: str = "paypal") -> str:
    txn = re.sub(r"[\s-]", "", raw or "").upper()
    if method == "upi":
        if not UTR_RE.match(txn):
            raise HTTPException(status_code=400, detail="That doesn't look like a UPI reference. It's the 12-digit "
                                                        "UTR (or UPI Ref No.) shown on your payment receipt.")
    elif not TXN_RE.match(txn):
        raise HTTPException(status_code=400, detail="That doesn't look like a PayPal transaction ID "
                                                    "(it's 17 letters and numbers, shown on the PayPal receipt).")
    return txn


def _txn_already_used(db: Session, txn: str, exclude_id: int) -> bool:
    if db.query(Payment).filter(Payment.payment_id == txn).first():
        return True
    return db.query(PaymentRequest).filter(PaymentRequest.paypal_transaction_id == txn,
                                           PaymentRequest.id != exclude_id,
                                           PaymentRequest.status.in_(("submitted", "confirmed"))).first() is not None


class SubmitIn(BaseModel):
    # PayPal transaction ID (US) or 12-digit UPI UTR (India). `paypal_transaction_id` is the older field name.
    transaction_id: Optional[str] = None
    paypal_transaction_id: Optional[str] = None
    payer_email: Optional[EmailStr] = None
    note: Optional[str] = Field(default=None, max_length=500)


@router.post("/payment-requests/{request_id}/submit")
def submit_payment(request_id: int, req: SubmitIn, current_user: User = Depends(RoleRequired("owner", "admin")),
                   db: Session = Depends(get_db)):
    _expire_stale(db, current_user.organization_id)
    r = _own_request(db, current_user, request_id)
    if r.status != "awaiting_payment":
        raise HTTPException(status_code=409, detail=f"This request is {r.status.replace('_', ' ')}.")
    txn = _clean_txn(req.transaction_id or req.paypal_transaction_id or "", r.method or "paypal")
    if _txn_already_used(db, txn, r.id):
        raise HTTPException(status_code=409, detail="That payment reference has already been used.")
    r.paypal_transaction_id, r.payer_email, r.customer_note = txn, req.payer_email, req.note
    r.status, r.submitted_at = "submitted", _now()
    db.add(AuditLog(organization_id=r.organization_id, user_id=current_user.id, action="payment_submitted",
                    entity_type="PaymentRequest", entity_id=r.id, changes=txn))
    db.commit()
    org = db.query(Organization).filter(Organization.id == r.organization_id).first()
    upi = (r.method or "paypal") == "upi"
    _notify_admins(f"FoodSavo payment to confirm: {r.reference}",
                   f"{org.name if org else 'An organization'} reports a {'UPI' if upi else 'PayPal'} payment.\n\n"
                   f"Reference: {r.reference}\nAmount due: {format_money(r.amount_cents / 100, r.currency or 'USD')}\n"
                   f"Plan: {r.plan_code} / {r.billing_interval} / {r.quantity} location(s)\n"
                   f"{'UPI UTR' if upi else 'PayPal transaction ID'}: {txn}\nPayer email: {r.payer_email or '-'}\n\n"
                   f"Check {'your bank or UPI app' if upi else 'PayPal'}, then confirm or reject: {link('/admin/payments')}")
    return _req_out(r)


@router.post("/payment-requests/{request_id}/cancel")
def cancel_payment_request(request_id: int, current_user: User = Depends(RoleRequired("owner", "admin")),
                           db: Session = Depends(get_db)):
    r = _own_request(db, current_user, request_id)
    if r.status != "awaiting_payment":
        raise HTTPException(status_code=409, detail="Only unpaid requests can be cancelled. "
                                                    "If you already paid, contact support.")
    r.status = "cancelled"
    db.commit()
    return _req_out(r)


def _set_cancel_flag(db: Session, user: User, value: bool) -> dict:
    sub = db.query(Subscription).filter(Subscription.organization_id == user.organization_id).first()
    if not sub or sub.status not in (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE):
        raise HTTPException(status_code=409, detail="There's no paid plan to change.")
    sub.cancel_at_period_end = value
    db.add(AuditLog(organization_id=user.organization_id, user_id=user.id,
                    action="billing_cancel" if value else "billing_resume", entity_type="Subscription"))
    db.commit()
    return {"cancel_at_period_end": value, "current_period_end": sub.current_period_end}


@router.post("/cancel")
def cancel_plan(current_user: User = Depends(RoleRequired("owner")), db: Session = Depends(get_db)):
    """Access continues until the end of the paid period; nothing is renewed after that."""
    return _set_cancel_flag(db, current_user, True)


@router.post("/resume")
def resume_plan(current_user: User = Depends(RoleRequired("owner")), db: Session = Depends(get_db)):
    return _set_cancel_flag(db, current_user, False)


@router.get("/history")
def history(current_user: User = Depends(RoleRequired("owner", "admin")), db: Session = Depends(get_db)):
    rows = db.query(Payment).filter(Payment.organization_id == current_user.organization_id) \
        .order_by(Payment.created_at.desc()).limit(100).all()
    return [{"date": p.created_at, "amount": (p.amount_cents or 0) / 100,
             "amount_usd": (p.amount_cents or 0) / 100 if (p.currency or "USD") == "USD" else None, "currency": p.currency,
             "status": p.status, "plan": p.plan_id, "interval": p.billing_cycle, "reference": p.order_id,
             "gateway": p.gateway, "transaction_id": p.payment_id} for p in rows]


# ---------------------------------------------------------------------------
# FoodSavo staff
# ---------------------------------------------------------------------------

@router.get("/admin/payment-requests")
def admin_list(status: Optional[str] = "submitted", admin: User = Depends(platform_admin),
               db: Session = Depends(get_db)):
    _expire_stale(db)
    q = db.query(PaymentRequest)
    if status and status != "all":
        q = q.filter(PaymentRequest.status == status)
    rows = q.order_by(PaymentRequest.submitted_at.desc().nullslast(), PaymentRequest.created_at.desc()).limit(200).all()
    return [_req_out(r, include_org=True, db=db) for r in rows]


class ConfirmIn(BaseModel):
    # Required if the customer didn't submit one (e.g. you saw the payment in PayPal first)
    transaction_id: Optional[str] = None
    paypal_transaction_id: Optional[str] = None     # older field name, same meaning
    # What actually arrived (in the request's currency). If it differs from the amount due, allow_amount_mismatch is required.
    amount_received: Optional[float] = Field(default=None, ge=0)
    amount_received_usd: Optional[float] = Field(default=None, ge=0)    # older field name
    allow_amount_mismatch: bool = False
    note: Optional[str] = Field(default=None, max_length=500)


@router.post("/admin/payment-requests/{request_id}/confirm")
def admin_confirm(request_id: int, req: ConfirmIn, admin: User = Depends(platform_admin),
                  db: Session = Depends(get_db)):
    r = db.query(PaymentRequest).filter(PaymentRequest.id == request_id).with_for_update().first()
    if not r:
        raise HTTPException(status_code=404, detail="Payment request not found")
    if r.status not in OPEN_STATUSES + ("expired",):
        raise HTTPException(status_code=409, detail=f"Request is already {r.status}.")
    method, currency = r.method or "paypal", r.currency or "USD"
    given_txn = req.transaction_id or req.paypal_transaction_id
    txn = _clean_txn(given_txn, method) if given_txn else r.paypal_transaction_id
    if not txn:
        raise HTTPException(status_code=400, detail="Enter the payment reference you verified "
                                                    f"({'UPI UTR' if method == 'upi' else 'PayPal transaction ID'}).")
    if _txn_already_used(db, txn, r.id):
        raise HTTPException(status_code=409, detail="That payment reference was already used for another payment.")
    got = req.amount_received if req.amount_received is not None else req.amount_received_usd
    received = round(got * 100) if got is not None else r.amount_cents
    if received != r.amount_cents and not req.allow_amount_mismatch:
        raise HTTPException(status_code=400, detail=f"Received {format_money(received / 100, currency)} but "
                                                    f"{format_money(r.amount_cents / 100, currency)} "
                                                    "is due. Tick 'accept different amount' to confirm anyway.")

    sub = db.query(Subscription).filter(Subscription.organization_id == r.organization_id).first()
    if not sub:
        sub = Subscription(organization_id=r.organization_id)
        db.add(sub)
    now = _now()
    current_end = _aware(sub.current_period_end)
    same_terms = (sub.status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE)
                  and sub.plan_code == r.plan_code and (sub.quantity or 1) == r.quantity
                  and sub.billing_interval == r.billing_interval)
    # A renewal on the same terms extends from the current end; otherwise the new plan starts now
    start = current_end if same_terms and current_end and current_end > now else now
    end = add_months(start, 1 if r.billing_interval == "month" else 12)

    sub.status, sub.plan_code = SubscriptionStatus.ACTIVE, r.plan_code
    sub.billing_interval, sub.quantity = r.billing_interval, r.quantity
    sub.current_period_end, sub.cancel_at_period_end = end, False
    sub.billing_date = now
    r.status, r.paypal_transaction_id = "confirmed", txn
    r.reviewed_at, r.reviewed_by_user_id, r.review_note = now, admin.id, req.note
    r.period_start, r.period_end = start, end
    db.add(Payment(user_id=r.created_by_user_id, organization_id=r.organization_id, gateway=method,
                   order_id=r.reference, payment_id=txn, plan_id=r.plan_code, billing_cycle=r.billing_interval,
                   amount_cents=received, currency=r.currency, status="paid"))
    db.add(AuditLog(organization_id=r.organization_id, user_id=admin.id, action="payment_confirmed",
                    entity_type="PaymentRequest", entity_id=r.id,
                    changes=f"{r.reference} {txn} {format_money(received / 100, currency)} → {end.date()}"))
    db.commit()
    _notify_customer(db, r, "Your FoodSavo payment is confirmed",
                     f"Thanks! We received your {'UPI' if method == 'upi' else 'PayPal'} payment "
                     f"({r.reference}, {format_money(received / 100, currency)}).\n"
                     f"Your {PLANS[r.plan_code]['name']} plan for {r.quantity} location(s) is active until "
                     f"{end.strftime('%B %d, %Y')}.\n\n{link('/plans')}")
    return _req_out(r, include_org=True, db=db)


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/admin/payment-requests/{request_id}/reject")
def admin_reject(request_id: int, req: RejectIn, admin: User = Depends(platform_admin), db: Session = Depends(get_db)):
    r = db.query(PaymentRequest).filter(PaymentRequest.id == request_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Payment request not found")
    if r.status not in OPEN_STATUSES:
        raise HTTPException(status_code=409, detail=f"Request is already {r.status}.")
    r.status, r.reviewed_at, r.reviewed_by_user_id, r.review_note = "rejected", _now(), admin.id, req.reason
    db.add(AuditLog(organization_id=r.organization_id, user_id=admin.id, action="payment_rejected",
                    entity_type="PaymentRequest", entity_id=r.id, changes=req.reason))
    db.commit()
    _notify_customer(db, r, "We couldn't confirm your FoodSavo payment",
                     f"We couldn't match payment {r.reference} in {'your UPI payments' if r.method == 'upi' else 'PayPal'}.\n"
                     f"Reason: {req.reason}\n\n"
                     f"You can start a new payment from {link('/plans')} or reply to this email.")
    return _req_out(r, include_org=True, db=db)


@router.get("/admin/accounts")
def admin_accounts(admin: User = Depends(platform_admin), db: Session = Depends(get_db)):
    """Paid and lapsed accounts with renewal dates, so you know whom to follow up with."""
    out = []
    for sub, org in db.query(Subscription, Organization).join(Organization, Organization.id == Subscription.organization_id) \
            .filter(Subscription.status.in_((SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE))).all():
        st = plan_state(db, org.id)
        out.append({"organization_id": org.id, "organization_name": org.name, "state": st["state"],
                    "plan_code": sub.plan_code, "interval": sub.billing_interval, "locations": sub.quantity,
                    "current_period_end": sub.current_period_end, "cancel_at_period_end": bool(sub.cancel_at_period_end)})
    out.sort(key=lambda a: _aware(a["current_period_end"]) or _now())
    return out
