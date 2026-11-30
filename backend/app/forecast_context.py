"""
Database inputs for the item forecast engine (app.ml.item_forecast.ForecastContext):

  groups         menu item -> substitution_group, from this location's menus
  future_promos  planned PROMO overrides in the forecast window, per date and item
  depletion      dates an ingredient in an item's recipe ran out, from the stock movement log
  hourly         hourly item sales recorded from POS syncs (Square)
"""
from datetime import date, timedelta
from typing import Dict, Optional, Tuple

import pandas as pd
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.ml.demand_cleaning import depletion_dates, item_depletion
from app.ml.item_forecast import ForecastContext
from app.models.db_models import (
    DemandOverride, ItemSaleHourly, Menu, MenuItem, OverrideType, Recipe, StockMovement,
)


def substitution_groups(db: Session, org_id: int, location_id: int) -> Dict[str, str]:
    rows = db.query(MenuItem.dish_name, MenuItem.substitution_group).join(Menu, Menu.id == MenuItem.menu_id).filter(
        Menu.organization_id == org_id, Menu.location_id == location_id,
        MenuItem.substitution_group.isnot(None), MenuItem.substitution_group != "",
    ).all()
    return {n.strip().lower(): g for n, g in rows}


def planned_promos(db: Session, org_id: int, location_id: int, start: date, end: date) -> Dict[Tuple[date, str], dict]:
    """
    Active PROMO overrides overlapping [start, end] (this location or org-wide).
    own=True only when the override is discount-only (multiplier 1, no unit boost): the model then estimates the
    item's own lift. With a manager multiplier the item's own lift is already set by hand, so only same-group
    siblings react to it.
    """
    rows = db.query(DemandOverride).filter(
        DemandOverride.organization_id == org_id,
        DemandOverride.is_active.is_(True),
        DemandOverride.override_type == OverrideType.PROMO,
        DemandOverride.start_date <= end, DemandOverride.end_date >= start,
        or_(DemandOverride.location_id == location_id, DemandOverride.location_id.is_(None)),
    ).all()
    out: Dict[Tuple[date, str], dict] = {}
    for o in rows:
        discount_only = abs(float(o.multiplier or 1.0) - 1.0) < 1e-9 and not (o.additive_units or 0)
        d = max(o.start_date, start)
        while d <= min(o.end_date, end):
            k = (d, o.menu_item_name.strip().lower())
            prev = out.get(k, {"own": False, "disc": 0.0})
            out[k] = {"own": prev["own"] or discount_only, "disc": max(prev["disc"], float(o.discount_pct or 0.0)),
                      "label": o.label or prev.get("label")}
            d += timedelta(days=1)
    return out


def ingredient_stockouts(db: Session, org_id: int, location_id: int) -> Dict[str, set]:
    moves = db.query(StockMovement.ingredient_id, StockMovement.movement_date, StockMovement.movement_type,
                     StockMovement.quantity).filter(
        StockMovement.organization_id == org_id, StockMovement.location_id == location_id,
    ).order_by(StockMovement.movement_date, StockMovement.id).all()
    if not moves:
        return {}
    links = db.query(Recipe.ingredient_id, MenuItem.dish_name).join(MenuItem, MenuItem.id == Recipe.menu_item_id) \
        .join(Menu, Menu.id == MenuItem.menu_id).filter(
            Menu.organization_id == org_id, Menu.location_id == location_id, Recipe.ingredient_id.isnot(None),
        ).all()
    return item_depletion(depletion_dates([tuple(m) for m in moves]), [tuple(l) for l in links])


def hourly_sales(db: Session, org_id: int, location_id: int) -> Optional[pd.DataFrame]:
    rows = db.query(ItemSaleHourly.sale_date, ItemSaleHourly.hour, ItemSaleHourly.menu_item_name,
                    ItemSaleHourly.quantity).filter(
        ItemSaleHourly.organization_id == org_id, ItemSaleHourly.location_id == location_id,
    ).all()
    if not rows:
        return None
    return pd.DataFrame(rows, columns=["sale_date", "hour", "menu_item_name", "quantity"])


def build_context(db: Session, org_id: int, location_id: int, start: date, end: date,
                  include_promos: bool = True) -> ForecastContext:
    return ForecastContext(
        groups=substitution_groups(db, org_id, location_id),
        future_promos=planned_promos(db, org_id, location_id, start, end) if include_promos else {},
        depletion=ingredient_stockouts(db, org_id, location_id),
        hourly=hourly_sales(db, org_id, location_id),
    )
