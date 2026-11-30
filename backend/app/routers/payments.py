"""
Razorpay payment integration — USD only.

Flow:
  1. POST /payments/create-order  → creates Razorpay order in USD cents, returns order_id
  2. Frontend opens Razorpay modal (currency=USD → PayPal shown automatically)
  3. POST /payments/verify-payment → HMAC-SHA256 signature check, activates subscription
"""

import hmac
import hashlib
import logging
from datetime import datetime, timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.middleware import CurrentUser
from app.models.db_models import (
    Payment, Subscription, SubscriptionPlan, SubscriptionStatus, User,
)

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/payments", tags=["payments"])

# Razorpay base URL
_RZP_BASE = "https://api.razorpay.com/v1"


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class CreateOrderRequest(BaseModel):
    plan_id: str          # "core" | "intelligence" | "command"
    plan_name: str        # Human-readable, e.g. "Core"
    amount_usd: float     # Dollar amount, e.g. 149.00
    billing_cycle: str = "monthly"  # "monthly" | "annual"


class CreateOrderResponse(BaseModel):
    order_id: str
    amount: int           # USD cents
    currency: str         # "USD"
    key_id: str
    plan_id: str
    plan_name: str
    user_name: str
    user_email: str


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    plan_id: str
    billing_cycle: str = "monthly"


class VerifyPaymentResponse(BaseModel):
    success: bool
    message: str
    plan_id: str
    order_id: str


# ── Helpers ───────────────────────────────────────────────────────────────────

def _rzp_auth() -> tuple[str, str]:
    """Return (key_id, key_secret) or raise if not configured."""
    key_id = settings.RAZORPAY_KEY_ID
    secret = settings.RAZORPAY_KEY_SECRET
    if not key_id or not secret:
        raise HTTPException(
            status_code=503,
            detail="Payment gateway not configured. Contact support.",
        )
    return key_id, secret


def _dollars_to_cents(amount_usd: float) -> int:
    """Convert dollar amount to USD cents (Razorpay unit for USD)."""
    return int(round(amount_usd * 100))


# ── Endpoints ─────────────────────────────────────────────────────────────────

# Retired: amount came from the client.
async def _create_order_retired(
    req: CreateOrderRequest,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """
    Create a Razorpay order in USD.

    Razorpay automatically hides Indian payment methods (UPI, Netbanking,
    Indian wallets) when currency=USD on Individual accounts, and surfaces
    PayPal as the sole payment option — no frontend config needed.
    """
    key_id, key_secret = _rzp_auth()

    amount_cents = _dollars_to_cents(req.amount_usd)
    if amount_cents < 100:
        raise HTTPException(status_code=400, detail="Amount must be at least $1.00 USD.")

    # Build the order payload exactly as Razorpay requires for USD / PayPal
    payload = {
        "amount": amount_cents,         # e.g. 14900 for $149.00
        "currency": "USD",              # triggers PayPal-only flow
        "receipt": f"fs_{current_user.id}_{req.plan_id}_{int(datetime.utcnow().timestamp())}",
        "notes": {
            "plan_id":      req.plan_id,
            "plan_name":    req.plan_name,
            "billing_cycle": req.billing_cycle,
            "user_id":      str(current_user.id),
            "user_name":    current_user.full_name or "",
            "user_email":   current_user.email,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{_RZP_BASE}/orders",
                json=payload,
                auth=(key_id, key_secret),
            )
        if resp.status_code not in (200, 201):
            detail = resp.json().get("error", {}).get("description", resp.text)
            logger.error(f"[Payments] Razorpay order creation failed: {detail}")
            raise HTTPException(status_code=502, detail=f"Payment gateway error: {detail}")

        order = resp.json()
        logger.info(
            f"[Payments] Order created: {order['id']} | "
            f"user={current_user.id} | plan={req.plan_id} | ${req.amount_usd}"
        )

        return CreateOrderResponse(
            order_id=order["id"],
            amount=amount_cents,
            currency="USD",
            key_id=key_id,
            plan_id=req.plan_id,
            plan_name=req.plan_name,
            user_name=current_user.full_name or "",
            user_email=current_user.email,
        )

    except httpx.RequestError as exc:
        logger.error(f"[Payments] Network error calling Razorpay: {exc}")
        raise HTTPException(status_code=502, detail="Could not reach payment gateway. Try again.")


# Retired: activated client-chosen plans.
async def _verify_payment_retired(
    req: VerifyPaymentRequest,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """
    Verify Razorpay HMAC-SHA256 signature and activate the subscription.
    """
    _, key_secret = _rzp_auth()

    # Reconstruct the signed payload Razorpay uses
    message = f"{req.razorpay_order_id}|{req.razorpay_payment_id}"
    expected = hmac.new(
        key_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, req.razorpay_signature):
        logger.warning(
            f"[Payments] Signature mismatch for order {req.razorpay_order_id} "
            f"user={current_user.id}"
        )
        raise HTTPException(status_code=400, detail="Payment signature verification failed.")

    # Look up the matching SubscriptionPlan by name (case-insensitive)
    plan_name_map = {
        "core":         "Core",
        "intelligence": "Intelligence",
        "command":      "Command",
    }
    db_plan_name = plan_name_map.get(req.plan_id.lower())
    plan = db.query(SubscriptionPlan).filter(
        SubscriptionPlan.name == db_plan_name
    ).first() if db_plan_name else None

    # Determine billing period
    days = 365 if req.billing_cycle == "annual" else 30

    # Persist payment record
    payment_record = Payment(
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        order_id=req.razorpay_order_id,
        payment_id=req.razorpay_payment_id,
        plan_id=req.plan_id,
        billing_cycle=req.billing_cycle,
        status="completed",
    )
    db.add(payment_record)

    # Activate / upgrade subscription
    subscription = db.query(Subscription).filter(
        Subscription.organization_id == current_user.organization_id
    ).first()

    if subscription:
        subscription.status = SubscriptionStatus.ACTIVE
        subscription.plan_id = plan.id if plan else subscription.plan_id
        subscription.trial_end_date = None
        subscription.billing_date = datetime.utcnow()
        subscription.next_billing_date = datetime.utcnow() + timedelta(days=days)
    else:
        subscription = Subscription(
            organization_id=current_user.organization_id,
            plan_id=plan.id if plan else None,
            status=SubscriptionStatus.ACTIVE,
            billing_date=datetime.utcnow(),
            next_billing_date=datetime.utcnow() + timedelta(days=days),
        )
        db.add(subscription)

    db.commit()

    logger.info(
        f"[Payments] Payment verified: {req.razorpay_payment_id} | "
        f"user={current_user.id} | plan={req.plan_id} | cycle={req.billing_cycle}"
    )

    return VerifyPaymentResponse(
        success=True,
        message="Payment verified. Your subscription is now active.",
        plan_id=req.plan_id,
        order_id=req.razorpay_order_id,
    )


@router.get("/history")
def payment_history(
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """Return past payments for the current user's organisation."""
    payments = (
        db.query(Payment)
        .filter(Payment.organization_id == current_user.organization_id)
        .order_by(Payment.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "order_id":     p.order_id,
            "payment_id":   p.payment_id,
            "plan_id":      p.plan_id,
            "billing_cycle": p.billing_cycle,
            "status":       p.status,
            "created_at":   p.created_at,
        }
        for p in payments
    ]


@router.post("/create-order")
@router.post("/verify-payment")
def razorpay_retired():
    """The Razorpay flow accepted client-supplied amounts and plans. Billing now uses PayPal with staff confirmation."""
    raise HTTPException(status_code=410, detail="This checkout is no longer available. Use Plans & billing.")
