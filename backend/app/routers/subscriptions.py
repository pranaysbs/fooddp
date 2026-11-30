"""
Subscription and billing management.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from app.database import get_db
from app.models.db_models import Subscription, SubscriptionPlan, User, Organization, SubscriptionStatus
from app.middleware import CurrentUser, RoleRequired
from app.config import settings
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


class PlanOut(BaseModel):
    """Subscription plan response."""
    id: int
    name: str
    description: Optional[str]
    monthly_price: float
    annual_price: float
    max_locations: int
    max_users: int

    class Config:
        from_attributes = True


class SubscriptionOut(BaseModel):
    """Subscription response."""
    id: int
    organization_id: int
    plan_id: Optional[int]
    status: str
    trial_end_date: Optional[datetime]
    billing_date: Optional[datetime]
    next_billing_date: Optional[datetime]
    plan: Optional[PlanOut]

    class Config:
        from_attributes = True


class UpgradeRequest(BaseModel):
    """Upgrade subscription request."""
    plan_id: int
    billing_frequency: str = "monthly"  # monthly or annual


@router.get("/plans", response_model=List[PlanOut])
def list_plans(db: Session = Depends(get_db)):
    """Current plans (prices in USD cents per location). Legacy plans stay in the DB for old subscribers."""
    import json as _json
    from app.access import PLANS
    names = [p["name"] for p in PLANS.values()]
    rows = {r.name: r for r in db.query(SubscriptionPlan).filter(SubscriptionPlan.name.in_(names)).all()}
    changed = False
    for code, plan in PLANS.items():
        if plan["name"] not in rows:
            row = SubscriptionPlan(
                name=plan["name"], description=plan["description"],
                monthly_price=float(plan["price_month_cents"] or 0), annual_price=float(plan["price_year_cents"] or 0),
                max_locations=10_000, max_users=10_000,
                features=_json.dumps({"code": code, "per_location": True, "features": sorted(plan["features"])}))
            db.add(row)
            rows[plan["name"]] = row
            changed = True
    if changed:
        db.commit()
    return [rows[n] for n in names]


@router.get("/current", response_model=SubscriptionOut)
def get_current_subscription(
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Get current user's organization subscription."""
    subscription = db.query(Subscription).filter(
        Subscription.organization_id == current_user.organization_id
    ).first()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    return subscription


@router.get("/current/status")
def get_subscription_status(
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Get subscription status and trial info."""
    subscription = db.query(Subscription).filter(
        Subscription.organization_id == current_user.organization_id
    ).first()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    # Check trial status
    if subscription.status == SubscriptionStatus.TRIAL:
        if subscription.trial_end_date:
            # PostgreSQL returns timezone-aware values; compare aware with aware
            from datetime import timezone as _tz
            end = subscription.trial_end_date
            end = end if end.tzinfo else end.replace(tzinfo=_tz.utc)
            days_remaining = (end - datetime.now(_tz.utc)).days
            trial_active = days_remaining > 0
        else:
            trial_active = False
            days_remaining = 0
    else:
        trial_active = False
        days_remaining = 0
    
    return {
        "status": subscription.status.value,
        "plan": subscription.plan.name if subscription.plan else None,
        "trial_active": trial_active,
        "trial_days_remaining": max(0, days_remaining),
        "trial_end_date": subscription.trial_end_date,
        "billing_date": subscription.billing_date,
        "next_billing_date": subscription.next_billing_date,
    }


@router.get("/current/features")
def get_current_features(
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Get available features and limits for current user's subscription."""
    from app.access import plan_state
    st = plan_state(db, current_user.organization_id)
    return {"state": st["state"], "plan_code": st["plan_code"], "features": sorted(st["features"]),
            "max_locations": st["max_locations"]}


@router.post("/upgrade")
def upgrade_subscription(
    req: UpgradeRequest,
    current_user: User = Depends(RoleRequired("owner", "admin")),
    db: Session = Depends(get_db)
):
    """
    Plan changes never mark an account as paid here. With PayPal configured, customers use
    /billing/payment-requests and FoodSavo staff confirm the payment. In pilot mode the
    preferred plan is recorded while the account stays on its trial.
    """
    from app.routers.billing import pilot_mode
    if not pilot_mode():
        raise HTTPException(status_code=409, detail="Choose a plan on the Plans & billing page to pay with PayPal.")
    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.id == req.plan_id).first()
    sub = db.query(Subscription).filter(Subscription.organization_id == current_user.organization_id).first()
    if not plan or not sub:
        raise HTTPException(status_code=404, detail="Plan or subscription not found")
    sub.plan_id = plan.id
    return_code = plan.name.lower()
    db.commit()
    return {"message": "Pilot mode: plan preference saved. No payment was taken.", "plan": plan.name,
            "status": sub.status.value, "plan_code": return_code}


@router.post("/cancel")
def cancel_subscription(
    current_user: User = Depends(RoleRequired("owner", "admin")),
    db: Session = Depends(get_db)
):
    """Cancel subscription."""
    subscription = db.query(Subscription).filter(
        Subscription.organization_id == current_user.organization_id
    ).first()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    
    subscription.status = SubscriptionStatus.CANCELLED
    subscription.cancelled_at = datetime.utcnow()
    db.commit()
    
    return {"message": "Subscription cancelled"}


@router.get("/admin/metrics")
def get_subscription_metrics(
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Platform-wide metrics. Only for FoodSavo staff listed in PLATFORM_ADMIN_EMAILS."""
    if current_user.email.lower() not in settings.platform_admin_emails:
        raise HTTPException(status_code=404, detail="Not found")
    all_subs = db.query(Subscription).all()
    from app.access import PLANS, LEGACY_PLAN_CODES
    mrr_cents = 0
    for s in all_subs:
        if s.status == SubscriptionStatus.ACTIVE:
            code = LEGACY_PLAN_CODES.get(s.plan_code or "", s.plan_code or "starter")
            per = (PLANS.get(code) or PLANS["starter"])["price_month_cents"] or 0
            mrr_cents += per * (s.quantity or 1) if (s.billing_interval or "month") == "month" else \
                ((PLANS.get(code) or PLANS["starter"])["price_year_cents"] or 0) * (s.quantity or 1) / 12
    return {
        "total_subscriptions": len(all_subs),
        "active_subscriptions": sum(s.status == SubscriptionStatus.ACTIVE for s in all_subs),
        "trials": sum(s.status == SubscriptionStatus.TRIAL for s in all_subs),
        "cancelled": sum(s.status == SubscriptionStatus.CANCELLED for s in all_subs),
        "mrr_usd": round(mrr_cents / 100, 2),
        "arr_usd": round(mrr_cents * 12 / 100, 2),
    }
