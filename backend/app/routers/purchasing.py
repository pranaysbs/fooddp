"""
Purchasing recommendations: what to buy, how much, why, and by when.

For each stocked ingredient at a location:
  usage over horizon = forecast servings × recipes      (source: "forecast_recipes")
                     or avg_daily_usage × horizon days  (source: "average_usage" fallback)
  safety stock       = inventory.safety_stock, else SAFETY_STOCK_DAYS × daily usage
  need               = usage + safety stock − on hand
  order qty          = need rounded up to the pack size, and at least min_order_qty
  order by           = day stock is projected to reach safety stock, minus supplier lead time
"""
import math
from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.middleware import CurrentUser
from app.demand_adjust import effective_servings
from app.models.db_models import Ingredient, Inventory, User
from app.requirements_calc import ingredient_requirements
from app.access import get_location_or_404, require_feature
from app.us_calendar import local_today

router = APIRouter(prefix="/purchasing", tags=["purchasing"])

SAFETY_STOCK_DAYS = 2


class PurchaseRecommendation(BaseModel):
    ingredient_id: int
    ingredient_name: str
    unit: str
    current_stock: float
    safety_stock: float
    predicted_usage: float
    usage_source: str                    # forecast_recipes | average_usage
    to_purchase: float
    pack_size: Optional[float] = None
    packs: Optional[int] = None
    supplier: Optional[str] = None
    lead_time_days: int
    order_by: str                        # ISO date
    estimated_cost_usd: float
    reason: str
    urgency: str                         # critical | soon | optional


class PurchaseRecommendationsResponse(BaseModel):
    location_id: int
    forecast_horizon_days: int
    generated_at: str
    recommendations: List[PurchaseRecommendation]
    total_estimated_cost_usd: float
    summary: str
    gaps: dict = {}


def round_order(need: float, pack_size: Optional[float], min_qty: Optional[float]):
    """Round a raw need up to whole packs and the supplier minimum. Returns (qty, packs)."""
    qty = max(need, min_qty or 0.0)
    if pack_size and pack_size > 0:
        packs = math.ceil(qty / pack_size - 1e-9)
        return round(packs * pack_size, 3), packs
    return float(math.ceil(qty - 1e-9)), None


@router.get("/recommendations", response_model=PurchaseRecommendationsResponse)
def get_purchase_recommendations(
    location_id: int,
    horizon_days: int = 7,
    current_user: User = Depends(require_feature("purchasing")),
    db: Session = Depends(get_db),
):
    loc = get_location_or_404(db, current_user, location_id)
    horizon_days = min(max(horizon_days, 1), 30)
    today = local_today(loc.timezone)
    start, end = today + timedelta(days=1), today + timedelta(days=horizon_days)

    inventory_items = db.query(Inventory).filter(
        Inventory.organization_id == current_user.organization_id,
        Inventory.location_id == location_id,
    ).all()
    if not inventory_items:
        return PurchaseRecommendationsResponse(
            location_id=location_id, forecast_horizon_days=horizon_days,
            generated_at=today.isoformat(), recommendations=[], total_estimated_cost_usd=0.0,
            summary="No inventory records yet. Add stock levels on the Inventory page.",
        )

    # Forecast servings with active promo / spike overrides and intraday nowcasts applied
    fc = effective_servings(db, current_user.organization_id, location_id, start, end)
    reqs = ingredient_requirements(db, current_user.organization_id, location_id, fc)
    forecast_usage = {r["ingredient_id"]: r for r in reqs["ingredients"]}

    recs: List[PurchaseRecommendation] = []
    for inv in inventory_items:
        ing = db.query(Ingredient).filter(Ingredient.id == inv.ingredient_id).first()
        if not ing:
            continue
        if ing.id in forecast_usage:
            usage = forecast_usage[ing.id]["required_qty"]
            source = "forecast_recipes"
        elif inv.avg_daily_usage and inv.avg_daily_usage > 0:
            usage = inv.avg_daily_usage * horizon_days
            source = "average_usage"
        else:
            continue  # no basis for a recommendation; don't guess
        daily = usage / horizon_days
        on_hand = inv.current_stock or 0.0
        safety = inv.safety_stock if inv.safety_stock is not None else round(daily * SAFETY_STOCK_DAYS, 3)
        need = usage + safety - on_hand
        if need <= 0:
            continue

        qty, packs = round_order(need, ing.pack_size, ing.min_order_qty)
        lead = ing.lead_time_days or 0
        days_until_safety = (on_hand - safety) / daily if daily > 0 else horizon_days
        order_by = today + timedelta(days=max(0, math.floor(days_until_safety) - lead))
        days_left = on_hand / daily if daily > 0 else 999
        if on_hand <= safety or days_left <= lead + 1:
            urgency = "critical"
        elif (order_by - today).days <= 2:
            urgency = "soon"
        else:
            urgency = "optional"

        basis = ("forecast demand × recipes" if source == "forecast_recipes"
                 else "average daily usage (no forecast/recipe link yet)")
        reason = (f"Need {usage:.1f} {ing.unit} over {horizon_days} days from {basis}, "
                  f"plus {safety:.1f} safety stock; {on_hand:.1f} on hand.")
        if packs:
            reason += f" Rounded up to {packs} × {ing.pack_size:g} {ing.unit} packs."
        if lead:
            reason += f" Supplier lead time {lead} day(s)."

        recs.append(PurchaseRecommendation(
            ingredient_id=ing.id, ingredient_name=ing.name, unit=ing.unit or "units",
            current_stock=round(on_hand, 3), safety_stock=round(safety, 3),
            predicted_usage=round(usage, 3), usage_source=source, to_purchase=qty,
            pack_size=ing.pack_size, packs=packs, supplier=ing.supplier, lead_time_days=lead,
            order_by=order_by.isoformat(),
            estimated_cost_usd=round(qty * (ing.unit_cost or 0.0), 2),
            reason=reason, urgency=urgency,
        ))

    order = {"critical": 0, "soon": 1, "optional": 2}
    recs.sort(key=lambda r: (order[r.urgency], r.order_by, -r.estimated_cost_usd))
    total = round(sum(r.estimated_cost_usd for r in recs), 2)
    crit = sum(r.urgency == "critical" for r in recs)
    soon = sum(r.urgency == "soon" for r in recs)
    if crit:
        summary = f"{crit} ingredient(s) need ordering today."
    elif soon:
        summary = f"{soon} ingredient(s) should be ordered within 2 days."
    elif recs:
        summary = f"{len(recs)} item(s) to order for the next {horizon_days} days."
    else:
        summary = f"Stock covers the next {horizon_days} days."
    if not fc:
        summary += " No forecast found for this period, so average usage was used."

    return PurchaseRecommendationsResponse(
        location_id=location_id, forecast_horizon_days=horizon_days,
        generated_at=today.isoformat(), recommendations=recs,
        total_estimated_cost_usd=total, summary=summary,
        gaps={k: v for k, v in reqs.items() if k != "ingredients" and v},
    )
