"""
Item-level sales entry and demand forecasting.

  POST /sales/items                 manual entry (one or many rows)
  GET  /sales/items                 list item sales
  POST /forecast/generate           train + backtest + forecast, stores a versioned run
  GET  /forecast                    latest stored forecasts for a location
  GET  /forecast/accuracy           forecast vs actual for past dates
  GET  /forecast/runs               model versions and their backtest metrics
"""
import json
from datetime import date, timedelta
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.middleware import CurrentUser, RoleRequired
from app.ml.item_forecast import NOT_USED, TIER_ALPHA, TIER_LABEL, error_metrics, forecast_location, prepare, velocity_tiers
from app.forecast_context import build_context, substitution_groups
from app.models.db_models import (
    DemandImputation, ForecastRun, ItemForecast, ItemSale, Location, Menu, MenuItem, User, AuditLog,
)
from app.demand_adjust import effective_forecasts
from app.markets import org_market, use_market
from app.us_calendar import local_today

router = APIRouter(tags=["forecast"])

DAYPARTS = {"breakfast", "lunch", "dinner", "late_night", "all_day"}


from app.access import get_location_or_404, require_feature  # noqa: E402



# ---------------------------------------------------------------------------
# Item sales
# ---------------------------------------------------------------------------

class ItemSaleIn(BaseModel):
    sale_date: date
    menu_item_name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(ge=0)
    daypart: str = "all_day"
    revenue: Optional[float] = Field(default=None, ge=0)
    on_promotion: bool = False

    @field_validator("daypart")
    @classmethod
    def _daypart(cls, v):
        v = (v or "all_day").strip().lower()
        if v not in DAYPARTS:
            raise ValueError(f"daypart must be one of {sorted(DAYPARTS)}")
        return v


class ItemSalesBatch(BaseModel):
    location_id: int
    rows: List[ItemSaleIn] = Field(min_length=1, max_length=500)
    replace_existing: bool = False   # overwrite matching date/item/daypart instead of skipping


@router.post("/sales/items")
def add_item_sales(
    req: ItemSalesBatch,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager", "kitchen_staff")),
    db: Session = Depends(get_db),
):
    get_location_or_404(db, current_user, req.location_id)
    created = updated = skipped = 0
    for r in req.rows:
        name = r.menu_item_name.strip()
        existing = db.query(ItemSale).filter(
            ItemSale.organization_id == current_user.organization_id,
            ItemSale.location_id == req.location_id,
            ItemSale.sale_date == r.sale_date,
            ItemSale.daypart == r.daypart,
            func.lower(ItemSale.menu_item_name) == name.lower(),
        ).first()
        if existing:
            if req.replace_existing:
                existing.quantity = r.quantity
                existing.revenue = r.revenue
                existing.on_promotion = r.on_promotion
                updated += 1
            else:
                skipped += 1
            continue
        db.add(ItemSale(
            organization_id=current_user.organization_id, location_id=req.location_id,
            sale_date=r.sale_date, daypart=r.daypart, menu_item_name=name,
            quantity=r.quantity, revenue=r.revenue, on_promotion=r.on_promotion, source="manual",
        ))
        db.flush()
        created += 1
    db.commit()
    return {"created": created, "updated": updated, "skipped_duplicates": skipped}


@router.get("/sales/items")
def list_item_sales(
    location_id: int,
    days: int = 30,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    loc = get_location_or_404(db, current_user, location_id)
    since = local_today(loc.timezone) - timedelta(days=min(max(days, 1), 730))
    rows = db.query(ItemSale).filter(
        ItemSale.organization_id == current_user.organization_id,
        ItemSale.location_id == location_id,
        ItemSale.sale_date >= since,
    ).order_by(ItemSale.sale_date.desc()).limit(2000).all()
    return [{
        "id": r.id, "sale_date": r.sale_date.isoformat(), "daypart": r.daypart,
        "menu_item_name": r.menu_item_name, "quantity": r.quantity, "revenue": r.revenue,
        "source": r.source,
    } for r in rows]


# ---------------------------------------------------------------------------
# Forecast generation
# ---------------------------------------------------------------------------

class GenerateRequest(BaseModel):
    location_id: int
    horizon_days: int = Field(default=7, ge=1, le=30)


def _sales_frame(db: Session, org_id: int, location_id: int) -> pd.DataFrame:
    rows = db.query(
        ItemSale.sale_date, ItemSale.menu_item_name, ItemSale.daypart,
        ItemSale.quantity, ItemSale.revenue, ItemSale.on_promotion,
    ).filter(
        ItemSale.organization_id == org_id,
        ItemSale.location_id == location_id,
    ).all()
    return pd.DataFrame(rows, columns=["sale_date", "menu_item_name", "daypart", "quantity", "revenue", "on_promotion"])


def _save_imputations(db: Session, org_id: int, location_id: int, run_id: int, records: List[dict]) -> None:
    """Replace this location's stockout imputations with the ones used for this run."""
    db.query(DemandImputation).filter(
        DemandImputation.organization_id == org_id, DemandImputation.location_id == location_id,
    ).delete(synchronize_session=False)
    for r in records:
        db.add(DemandImputation(
            organization_id=org_id, location_id=location_id, sale_date=r["sale_date"], daypart=r["daypart"],
            menu_item_name=r["menu_item_name"], sold_qty=r["sold_qty"], imputed_qty=r["imputed_qty"],
            reason=r["reason"], detail=json.dumps(r.get("detail") or {}, default=str), was_imputed=True,
            forecast_run_id=run_id,
        ))


@router.post("/forecast/generate")
def generate_forecast(
    req: GenerateRequest,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    _plan: User = Depends(require_feature("forecasting")),
    db: Session = Depends(get_db),
):
    loc = get_location_or_404(db, current_user, req.location_id)
    sales = _sales_frame(db, current_user.organization_id, loc.id)
    start = local_today(loc.timezone) + timedelta(days=1)
    ctx = build_context(db, current_user.organization_id, loc.id, start, start + timedelta(days=req.horizon_days + 14))
    with use_market(org_market(db, current_user.organization_id)):
        out = forecast_location(sales, start, req.horizon_days, ctx)

    if out.method == "none":
        return {
            "location_id": loc.id, "method": "none", "reason": out.reason,
            "items": [], "next_step": "Import item-level sales or enter them manually to get forecasts.",
        }

    last_version = db.query(func.max(ForecastRun.version)).filter(
        ForecastRun.organization_id == current_user.organization_id,
        ForecastRun.location_id == loc.id,
    ).scalar() or 0
    run = ForecastRun(
        organization_id=current_user.organization_id, location_id=loc.id,
        version=last_version + 1, method_selected=out.method,
        history_days=out.history_days, items_count=len(out.items),
        training_rows=out.training_rows,
        metrics=json.dumps({"reason": out.reason, "backtest": out.metrics, "features_not_used": NOT_USED}),
    )
    db.add(run)
    db.flush()
    _save_imputations(db, current_user.organization_id, loc.id, run.id, out.imputations)

    # Replace any not-yet-happened forecasts for this location; past ones are kept for accuracy tracking
    first_date = out.items[0].dates[0] if out.items else start
    db.query(ItemForecast).filter(
        ItemForecast.organization_id == current_user.organization_id,
        ItemForecast.location_id == loc.id,
        ItemForecast.forecast_date >= first_date,
    ).delete(synchronize_session=False)

    for it in out.items:
        for d, p, lo, hi, ex in zip(it.dates, it.predicted, it.lower, it.upper, it.explanations):
            db.add(ItemForecast(
                organization_id=current_user.organization_id, location_id=loc.id,
                forecast_run_id=run.id, forecast_date=d, menu_item_name=it.item,
                predicted_qty=p, lower_qty=lo, upper_qty=hi,
                method=ex.get("method", out.method), data_sufficiency=it.sufficiency,
                explanation=json.dumps({**ex, "daypart_share": it.daypart_share,
                                        "velocity_tier": it.velocity_tier,
                                        "tier_label": TIER_LABEL.get(it.velocity_tier),
                                        "quantile_alpha": ex.get("quantile_alpha"),
                                        "substitution_group": it.substitution_group,
                                        "imputed_days": it.imputed_days}),
            ))
    db.add(AuditLog(organization_id=current_user.organization_id, user_id=current_user.id,
                    action="generate_forecast", entity_type="ForecastRun", entity_id=run.id))
    db.commit()

    # Active promo / spike overrides apply after the model
    last_date = max((d for it in out.items for d in it.dates), default=first_date)
    adjusted = {(e["date"], e["menu_item_name"].strip().lower()): e
                for e in effective_forecasts(db, current_user.organization_id, loc.id, first_date, last_date)}

    return {
        "location_id": loc.id,
        "forecast_run_id": run.id,
        "model_version": run.version,
        "method": out.method,
        "reason": out.reason,
        "history_days": out.history_days,
        "horizon_days": out.horizon_days,
        "horizon_note": out.horizon_note,
        "backtest": out.metrics,
        "features_not_used": NOT_USED,
        "skipped_items": out.skipped_items,
        "imputed_cells": len(out.imputations),
        "tier_counts": out.metrics.get("tier_counts"),
        "items": [_item_payload(it, adjusted) for it in out.items],
    }


def _item_payload(it, adjusted: Optional[dict] = None) -> dict:
    """predicted/lower/upper include any active overrides; baseline_qty is the model's own number."""
    adjusted = adjusted or {}
    days = []
    for d, p, lo, hi, ex in zip(it.dates, it.predicted, it.lower, it.upper, it.explanations):
        e = adjusted.get((d, it.item.strip().lower()))
        days.append({
            "date": d.isoformat(),
            "predicted_qty": e["predicted_qty"] if e else p,
            "lower_qty": e["lower_qty"] if e else lo,
            "upper_qty": e["upper_qty"] if e else hi,
            "baseline_qty": p,
            "explanation_tags": e["explanation_tags"] if e else list(ex.get("model_tags") or []),
            "explanation": ex,
        })
    return {
        "menu_item_name": it.item,
        "data_sufficiency": it.sufficiency,
        "history_days": it.history_days,
        "daypart_share": it.daypart_share,
        "velocity_tier": it.velocity_tier,
        "tier_label": TIER_LABEL.get(it.velocity_tier),
        "quantile_alpha": it.quantile_alpha,
        "substitution_group": it.substitution_group,
        "imputed_days": it.imputed_days,
        "volume_28d": it.volume_28d,
        "days": days,
    }


@router.get("/forecast")
def get_forecasts(
    location_id: int,
    start: Optional[date] = None,
    days: int = 7,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    loc = get_location_or_404(db, current_user, location_id)
    start = start or (local_today(loc.timezone) + timedelta(days=1))
    end = start + timedelta(days=min(max(days, 1), 30) - 1)
    # Stored model forecasts with active overrides and intraday nowcasts applied
    rows = effective_forecasts(db, current_user.organization_id, location_id, start, end)
    run = db.query(ForecastRun).filter(
        ForecastRun.organization_id == current_user.organization_id,
        ForecastRun.location_id == location_id,
    ).order_by(ForecastRun.version.desc()).first()
    return {
        "location_id": location_id,
        "start": start.isoformat(), "end": end.isoformat(),
        "latest_run": None if not run else {
            "id": run.id, "version": run.version, "method": run.method_selected,
            "created_at": run.created_at, "history_days": run.history_days,
        },
        "forecasts": [{
            "date": e["date"].isoformat(), "menu_item_name": e["menu_item_name"],
            "predicted_qty": e["predicted_qty"], "lower_qty": e["lower_qty"], "upper_qty": e["upper_qty"],
            "baseline_qty": e["baseline_qty"], "explanation_tags": e["explanation_tags"],
            "velocity_tier": e["velocity_tier"], "tier_label": e["tier_label"],
            "quantile_alpha": e["quantile_alpha"], "substitution_group": e["substitution_group"],
            "imputed_days": e["imputed_days"],
            "method": e["row"].method, "data_sufficiency": e["row"].data_sufficiency,
            "explanation": json.loads(e["row"].explanation) if e["row"].explanation else None,
        } for e in rows],
    }


@router.get("/forecast/velocity-tiers")
def get_velocity_tiers(
    location_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """
    Velocity tiers computed now from the trailing 28 days of stockout-cleaned sales: Tier A = top 20% of items
    ("Top 20% Hero", forecast at the 75th percentile), B = next 50% ("Standard"), C = bottom 30% ("Slow Mover").
    Menu items with no sales in the window are listed as C.
    """
    loc = get_location_or_404(db, current_user, location_id)
    org_id = current_user.organization_id
    groups = substitution_groups(db, org_id, loc.id)
    menu_names = [n for (n,) in db.query(MenuItem.dish_name).join(Menu, Menu.id == MenuItem.menu_id).filter(
        Menu.organization_id == org_id, Menu.location_id == loc.id)]
    sales = _sales_frame(db, org_id, loc.id)
    tiers, as_of, imputed = {}, None, {}
    if not sales.empty:
        today = local_today(loc.timezone)
        cleaning, data = prepare(sales, build_context(db, org_id, loc.id, today, today, include_promos=False))
        as_of = data.open_days[-1]
        tiers = velocity_tiers(data.qty, as_of)
        window_start = as_of - timedelta(days=28)
        for d, item in data.imputed:
            if d > window_start:
                imputed[item] = imputed.get(item, 0) + 1
    out = []
    seen = set()
    for item, t in tiers.items():
        seen.add(item.strip().lower())
        out.append({"menu_item_name": item, **t, "quantile_alpha": TIER_ALPHA[t["tier"]],
                    "substitution_group": groups.get(item.strip().lower()),
                    "imputed_days_28d": imputed.get(item, 0)})
    for n in sorted(set(menu_names)):
        if n.strip().lower() not in seen:
            seen.add(n.strip().lower())
            out.append({"menu_item_name": n, "tier": "C", "label": TIER_LABEL["C"], "rank": None,
                        "volume_28d": 0.0, "volume_share": 0.0, "quantile_alpha": TIER_ALPHA["C"],
                        "substitution_group": groups.get(n.strip().lower()), "imputed_days_28d": 0})
    return {
        "location_id": loc.id,
        "as_of": as_of.isoformat() if as_of else None,
        "window_days": 28,
        "labels": TIER_LABEL,
        "tier_alpha": TIER_ALPHA,
        "counts": {k: sum(1 for r in out if r["tier"] == k) for k in "ABC"},
        "items": out,
    }


@router.get("/forecast/imputations")
def list_imputations(
    location_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """Stockout days replaced with estimated demand in the latest forecast run (was_imputed=True)."""
    get_location_or_404(db, current_user, location_id)
    rows = db.query(DemandImputation).filter(
        DemandImputation.organization_id == current_user.organization_id,
        DemandImputation.location_id == location_id,
    ).order_by(DemandImputation.sale_date.desc(), DemandImputation.menu_item_name).limit(1000).all()
    return [{
        "sale_date": r.sale_date.isoformat(), "daypart": r.daypart, "menu_item_name": r.menu_item_name,
        "sold_qty": r.sold_qty, "imputed_qty": r.imputed_qty, "reason": r.reason, "was_imputed": r.was_imputed,
        "detail": json.loads(r.detail) if r.detail else None, "forecast_run_id": r.forecast_run_id,
    } for r in rows]


@router.get("/forecast/accuracy")
def forecast_accuracy(
    location_id: int,
    days: int = 28,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """Compare stored forecasts with what was actually sold, for past dates."""
    loc = get_location_or_404(db, current_user, location_id)
    today = local_today(loc.timezone)
    since = today - timedelta(days=min(max(days, 1), 365))
    fc = db.query(ItemForecast).filter(
        ItemForecast.organization_id == current_user.organization_id,
        ItemForecast.location_id == location_id,
        ItemForecast.forecast_date >= since,
        ItemForecast.forecast_date < today,
    ).all()
    actual_rows = db.query(
        ItemSale.sale_date, ItemSale.menu_item_name, func.sum(ItemSale.quantity),
    ).filter(
        ItemSale.organization_id == current_user.organization_id,
        ItemSale.location_id == location_id,
        ItemSale.sale_date >= since,
        ItemSale.sale_date < today,
    ).group_by(ItemSale.sale_date, ItemSale.menu_item_name).all()
    actual = {(d, n.lower()): float(q) for d, n, q in actual_rows}
    open_days = {d for d, _, _ in actual_rows}

    pairs = []
    for f in fc:
        if f.forecast_date not in open_days:
            continue  # no sales data entered for that day yet; can't judge the forecast
        a = actual.get((f.forecast_date, f.menu_item_name.lower()), 0.0)
        pairs.append((f.forecast_date, f.menu_item_name, a, f.predicted_qty))

    if not pairs:
        return {"location_id": location_id, "compared_points": 0, "overall": error_metrics([], []),
                "by_item": [], "by_day": [],
                "note": "No past forecasts with matching sales yet. Generate a forecast, then enter sales as days pass."}

    df = pd.DataFrame(pairs, columns=["date", "item", "actual", "predicted"])
    by_item = [{"menu_item_name": item, **error_metrics(g["actual"], g["predicted"])}
               for item, g in df.groupby("item")]
    by_item.sort(key=lambda r: (r["wape"] is None, -(r["wape"] or 0)))
    by_day = [{"date": d.isoformat(), "actual": float(g["actual"].sum()), "predicted": round(float(g["predicted"].sum()), 1)}
              for d, g in df.groupby("date")]
    return {
        "location_id": location_id,
        "compared_points": len(df),
        "overall": error_metrics(df["actual"], df["predicted"]),
        "by_item": by_item,
        "by_day": by_day,
    }


@router.get("/forecast/runs")
def forecast_runs(
    location_id: int,
    limit: int = 20,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    get_location_or_404(db, current_user, location_id)
    runs = db.query(ForecastRun).filter(
        ForecastRun.organization_id == current_user.organization_id,
        ForecastRun.location_id == location_id,
    ).order_by(ForecastRun.version.desc()).limit(min(limit, 100)).all()
    return [{
        "id": r.id, "version": r.version, "method": r.method_selected,
        "history_days": r.history_days, "items_count": r.items_count,
        "training_rows": r.training_rows, "created_at": r.created_at,
        "metrics": json.loads(r.metrics) if r.metrics else None,
    } for r in runs]
