"""
Stock movements, purchase records, valuation and expiry.

  POST /stock/movements                record a delivery, count, usage, waste or adjustment
  GET  /stock/movements                movement history for a location
  GET  /stock/valuation                on-hand value per ingredient (qty × unit cost)
  GET  /stock/alerts                   low stock + lots expiring soon
  GET  /stock/purchases/summary        food purchase spend by supplier and month
"""
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.access import get_location_or_404
from app.database import get_db
from app.middleware import CurrentUser, RoleRequired
from app.models.db_models import AuditLog, Ingredient, Inventory, StockMovement, User
from app.us_calendar import local_today

router = APIRouter(prefix="/stock", tags=["stock"])
MOVEMENT_TYPES = {"purchase", "count", "usage", "waste", "adjustment"}


class MovementIn(BaseModel):
    location_id: int
    ingredient_id: int
    movement_type: str
    # purchase/usage/waste: positive amount; adjustment: signed; count: the counted level
    quantity: float
    unit_cost: Optional[float] = Field(default=None, ge=0)
    supplier: Optional[str] = Field(default=None, max_length=200)
    invoice_ref: Optional[str] = Field(default=None, max_length=100)
    expires_on: Optional[date] = None
    movement_date: Optional[date] = None
    note: Optional[str] = Field(default=None, max_length=1000)


def apply_movement(inv: Inventory, movement_type: str, quantity: float) -> float:
    """Returns the signed change applied to stock."""
    current = inv.current_stock or 0.0
    if movement_type == "count":
        delta = quantity - current
    elif movement_type == "purchase":
        delta = abs(quantity)
    elif movement_type in ("usage", "waste"):
        delta = -abs(quantity)
    else:
        delta = quantity
    inv.current_stock = round(max(0.0, current + delta), 4)
    return delta


@router.post("/movements")
def record_movement(req: MovementIn,
                    current_user: User = Depends(RoleRequired("owner", "admin", "manager", "kitchen_staff")),
                    db: Session = Depends(get_db)):
    loc = get_location_or_404(db, current_user, req.location_id)
    if req.movement_type not in MOVEMENT_TYPES:
        raise HTTPException(status_code=400, detail=f"movement_type must be one of {sorted(MOVEMENT_TYPES)}")
    if req.movement_type != "adjustment" and req.quantity < 0:
        raise HTTPException(status_code=400, detail="Quantity can't be negative for this movement type")
    ing = db.query(Ingredient).filter(Ingredient.id == req.ingredient_id,
                                      Ingredient.organization_id == current_user.organization_id).first()
    if not ing:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    inv = db.query(Inventory).filter(Inventory.location_id == loc.id, Inventory.ingredient_id == ing.id,
                                     Inventory.organization_id == current_user.organization_id).first()
    if not inv:
        inv = Inventory(organization_id=current_user.organization_id, location_id=loc.id, ingredient_id=ing.id,
                        current_stock=0.0, reorder_level=0.0, avg_daily_usage=0.0)
        db.add(inv)
        db.flush()
    delta = apply_movement(inv, req.movement_type, req.quantity)
    unit_cost = req.unit_cost if req.unit_cost is not None else ing.unit_cost
    if req.movement_type == "purchase" and req.unit_cost is not None:
        ing.unit_cost = req.unit_cost  # latest purchase price becomes the current cost
    m = StockMovement(
        organization_id=current_user.organization_id, location_id=loc.id, ingredient_id=ing.id,
        movement_type=req.movement_type, quantity=round(delta, 4) if req.movement_type != "count" else req.quantity,
        unit_cost=unit_cost, total_cost=round(abs(delta) * (unit_cost or 0), 2) if req.movement_type == "purchase" else None,
        supplier=req.supplier or (ing.supplier if req.movement_type == "purchase" else None),
        invoice_ref=req.invoice_ref, expires_on=req.expires_on,
        movement_date=req.movement_date or local_today(loc.timezone), note=req.note,
        created_by_user_id=current_user.id,
    )
    db.add(m)
    db.add(AuditLog(organization_id=current_user.organization_id, user_id=current_user.id,
                    action=f"stock_{req.movement_type}", entity_type="Inventory", entity_id=inv.id))
    db.commit()
    return {"movement_id": m.id, "ingredient": ing.name, "change": round(delta, 4),
            "current_stock": inv.current_stock, "unit": ing.unit}


@router.get("/movements")
def list_movements(location_id: int, days: int = 30, ingredient_id: Optional[int] = None,
                   current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    loc = get_location_or_404(db, current_user, location_id)
    q = db.query(StockMovement, Ingredient.name, Ingredient.unit).join(
        Ingredient, Ingredient.id == StockMovement.ingredient_id).filter(
        StockMovement.organization_id == current_user.organization_id,
        StockMovement.location_id == loc.id,
        StockMovement.movement_date >= local_today(loc.timezone) - timedelta(days=min(max(days, 1), 365)))
    if ingredient_id:
        q = q.filter(StockMovement.ingredient_id == ingredient_id)
    return [{"id": m.id, "date": m.movement_date.isoformat(), "type": m.movement_type, "ingredient": name,
             "unit": unit, "quantity": m.quantity, "unit_cost": m.unit_cost, "total_cost": m.total_cost,
             "supplier": m.supplier, "invoice_ref": m.invoice_ref,
             "expires_on": m.expires_on.isoformat() if m.expires_on else None, "note": m.note}
            for m, name, unit in q.order_by(StockMovement.movement_date.desc(), StockMovement.id.desc()).limit(1000)]


@router.get("/valuation")
def valuation(location_id: int, current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    loc = get_location_or_404(db, current_user, location_id)
    rows = db.query(Inventory, Ingredient).join(Ingredient, Ingredient.id == Inventory.ingredient_id).filter(
        Inventory.organization_id == current_user.organization_id, Inventory.location_id == loc.id).all()
    items, total, missing = [], 0.0, []
    for inv, ing in rows:
        if ing.unit_cost is None:
            missing.append(ing.name)
        value = round((inv.current_stock or 0) * (ing.unit_cost or 0), 2)
        total += value
        items.append({"ingredient_id": ing.id, "ingredient": ing.name, "on_hand": inv.current_stock,
                      "unit": ing.unit, "unit_cost": ing.unit_cost, "value_usd": value})
    items.sort(key=lambda r: -r["value_usd"])
    return {"location_id": loc.id, "total_value_usd": round(total, 2), "items": items,
            "ingredients_without_cost": missing}


@router.get("/alerts")
def alerts(location_id: int, expiring_within_days: int = 3,
           current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    loc = get_location_or_404(db, current_user, location_id)
    today = local_today(loc.timezone)
    low = db.query(Inventory, Ingredient).join(Ingredient, Ingredient.id == Inventory.ingredient_id).filter(
        Inventory.organization_id == current_user.organization_id, Inventory.location_id == loc.id).all()
    low_stock = [{"ingredient": ing.name, "on_hand": inv.current_stock, "reorder_level": inv.reorder_level,
                  "unit": ing.unit}
                 for inv, ing in low if inv.reorder_level and (inv.current_stock or 0) < inv.reorder_level]
    lots = db.query(StockMovement, Ingredient).join(Ingredient, Ingredient.id == StockMovement.ingredient_id).filter(
        StockMovement.organization_id == current_user.organization_id, StockMovement.location_id == loc.id,
        StockMovement.movement_type == "purchase", StockMovement.expires_on.isnot(None),
        StockMovement.expires_on <= today + timedelta(days=expiring_within_days),
        StockMovement.expires_on >= today - timedelta(days=7)).all()
    on_hand = {inv.ingredient_id: inv.current_stock or 0 for inv, _ in low}
    expiring = [{"ingredient": ing.name, "received_qty": m.quantity, "unit": ing.unit,
                 "expires_on": m.expires_on.isoformat(), "expired": m.expires_on < today,
                 "on_hand_now": on_hand.get(ing.id, 0)}
                for m, ing in lots if on_hand.get(ing.id, 0) > 0]
    return {"location_id": loc.id, "low_stock": low_stock, "expiring": sorted(expiring, key=lambda r: r["expires_on"])}


@router.get("/purchases/summary")
def purchases_summary(location_id: Optional[int] = None, days: int = 90,
                      current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    from app.access import accessible_location_ids
    q = db.query(StockMovement).filter(StockMovement.organization_id == current_user.organization_id,
                                       StockMovement.movement_type == "purchase",
                                       StockMovement.movement_date >= date.today() - timedelta(days=min(days, 730)))
    if location_id:
        get_location_or_404(db, current_user, location_id)
        q = q.filter(StockMovement.location_id == location_id)
    else:
        allowed = accessible_location_ids(db, current_user)
        if allowed is not None:
            q = q.filter(StockMovement.location_id.in_(allowed))
    by_supplier, by_month, total = defaultdict(float), defaultdict(float), 0.0
    for m in q.all():
        cost = m.total_cost or 0
        total += cost
        by_supplier[m.supplier or "Unspecified"] += cost
        by_month[m.movement_date.strftime("%Y-%m")] += cost
    return {"total_usd": round(total, 2),
            "by_supplier": sorted([{"supplier": k, "total_usd": round(v, 2)} for k, v in by_supplier.items()],
                                  key=lambda r: -r["total_usd"]),
            "by_month": [{"month": k, "total_usd": round(v, 2)} for k, v in sorted(by_month.items())]}
