"""
Post-model demand adjustments: manager overrides (promos, viral spikes, local events) and intraday nowcasts.

The model's forecast is stored unchanged in item_forecasts (so accuracy tracking keeps measuring the model).
Every reader that turns a forecast into an action (forecast page, prep list, purchasing, store / HQ views) calls
effective_forecasts(), which applies, in this order:

  1. Overrides. The model's day quantity is split by the item's daypart shares. Each active override multiplies the
     daypart it targets (or every daypart when daypart is empty, or when the item has no history for that daypart),
     then additive_units are added to the day. Several overrides on the same day compound: multipliers multiply,
     additive units add up. The result never goes below 0.
  2. Intraday nowcast (today only). If an intraday velocity alert exists for the item and date, its nowcast_qty is
     used when it is higher than the override-adjusted quantity.

Prediction ranges are scaled by the same ratio as the point forecast.

Nowcast maths (see nowcast_item):
  expected_so_far = Σ_daypart  day_qty × share × cumulative_fraction(daypart, time now)
  ratio           = sold_so_far / expected_so_far          (spike when ratio >= 1.5)
  factor          = min(ratio, 3.0) for the daypart in progress; later dayparts today get 1 + (factor − 1) / 2
  nowcast         = sold_so_far + Σ_daypart remaining_demand × factor_for_that_daypart
The hourly curve inside each daypart is triangular (busiest in the middle of the window); dayparts use fixed
local-time windows (DAYPART_WINDOWS) because sales are recorded per day and daypart, not per hour.
"""
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.db_models import (
    DemandOverride, IntradayVelocityAlert, ItemForecast, ItemSale, Location, PrepTask,
)

TYPE_LABEL = {"PROMO": "Promo", "VIRAL_SPIKE": "Viral Spike", "LOCAL_EVENT": "Local Event"}

# Local-time windows [start_hour, end_hour) used for the expected hourly curve. late_night runs past midnight.
from app.ml.demand_cleaning import DAYPART_WINDOWS  # noqa: E402
SPIKE_RATIO = 1.5           # sold so far must be at least this many times the expected run-rate
MAX_FACTOR = 3.0            # cap on how far the rest of today is scaled
LATER_DAYPART_DAMPING = 0.5  # later dayparts get half of the lift
MIN_EXPECTED_SO_FAR = 2.0   # don't judge a spike on fewer expected units than this
MIN_SOLD_SO_FAR = 5.0       # ...or on fewer units actually sold


# ---------------------------------------------------------------------------
# Override maths (pure functions)
# ---------------------------------------------------------------------------

def override_type_value(o) -> str:
    t = o.override_type
    return t.value if hasattr(t, "value") else str(t)


def override_tag(o) -> str:
    """'Viral Spike: +150%', 'BOGO Promo: +100%, +20 units (lunch)'."""
    name = (o.label or "").strip() or TYPE_LABEL.get(override_type_value(o), "Override")
    bits = []
    m = float(o.multiplier if o.multiplier is not None else 1.0)
    if abs(m - 1.0) > 1e-9:
        bits.append(f"{round((m - 1.0) * 100):+d}%")
    add = int(o.additive_units or 0)
    if add:
        bits.append(f"{add:+d} units")
    disc = getattr(o, "discount_pct", None)
    if disc:
        bits.append(f"{round(disc * 100)}% off")
    tag = f"{name}: {', '.join(bits)}" if bits else name
    if o.daypart:
        tag += f" ({o.daypart.replace('_', ' ')})"
    return tag


def apply_overrides(base_qty: float, daypart_share: Optional[Dict[str, float]], overrides: Iterable) -> Tuple[float, List[str]]:
    """Return (adjusted day quantity, explanation tags)."""
    shares = {k: float(v) for k, v in (daypart_share or {}).items() if v} or {"all_day": 1.0}
    total_share = sum(shares.values()) or 1.0
    parts = {k: float(base_qty) * v / total_share for k, v in shares.items()}
    additive = 0.0
    tags: List[str] = []
    for o in overrides:
        m = float(o.multiplier if o.multiplier is not None else 1.0)
        if o.daypart and o.daypart in parts and len(parts) > 1:
            parts[o.daypart] *= m
        else:
            # whole day, or no sales history for that daypart (then the lift can only apply to the day)
            parts = {k: v * m for k, v in parts.items()}
        additive += float(o.additive_units or 0)
        tags.append(override_tag(o))
    return max(0.0, sum(parts.values()) + additive), tags


def _scale(value: Optional[float], ratio: Optional[float], fallback: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    if ratio is None:
        return fallback
    return round(value * ratio, 2)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def active_overrides(db: Session, org_id: int, location_id: Optional[int], start: date, end: date) -> List[DemandOverride]:
    """Active overrides overlapping [start, end] for this location, including org-wide ones."""
    q = db.query(DemandOverride).filter(
        DemandOverride.organization_id == org_id,
        DemandOverride.is_active.is_(True),
        DemandOverride.start_date <= end,
        DemandOverride.end_date >= start,
    )
    if location_id is not None:
        q = q.filter(or_(DemandOverride.location_id == location_id, DemandOverride.location_id.is_(None)))
    return q.order_by(DemandOverride.id).all()


def latest_alerts(db: Session, org_id: int, location_id: int, start: date, end: date) -> Dict[Tuple[date, str], IntradayVelocityAlert]:
    rows = db.query(IntradayVelocityAlert).filter(
        IntradayVelocityAlert.organization_id == org_id,
        IntradayVelocityAlert.location_id == location_id,
        IntradayVelocityAlert.alert_date >= start,
        IntradayVelocityAlert.alert_date <= end,
    ).order_by(IntradayVelocityAlert.id).all()
    out = {}
    for a in rows:                      # later rows win
        out[(a.alert_date, a.menu_item_name.strip().lower())] = a
    return out


def _explanation(row: ItemForecast) -> dict:
    try:
        return json.loads(row.explanation) if row.explanation else {}
    except (ValueError, TypeError):
        return {}


def effective_forecasts(db: Session, org_id: int, location_id: int, start: date, end: date) -> List[dict]:
    """Stored forecasts for [start, end] with overrides and nowcasts applied, ordered by date then item."""
    rows = db.query(ItemForecast).filter(
        ItemForecast.organization_id == org_id,
        ItemForecast.location_id == location_id,
        ItemForecast.forecast_date >= start,
        ItemForecast.forecast_date <= end,
    ).order_by(ItemForecast.forecast_date, ItemForecast.menu_item_name).all()
    if not rows:
        return []
    ovs = active_overrides(db, org_id, location_id, start, end)
    alerts = latest_alerts(db, org_id, location_id, start, end)
    out = []
    for r in rows:
        key = r.menu_item_name.strip().lower()
        matching = [o for o in ovs if o.menu_item_name.strip().lower() == key and o.start_date <= r.forecast_date <= o.end_date]
        ex = _explanation(r)
        share = ex.get("daypart_share") or {}
        qty, tags = apply_overrides(r.predicted_qty, share, matching)
        # Model-side tags (own / group promo, filled stockouts) come first, then manager overrides
        own_override = any(override_type_value(o) == "PROMO" for o in matching)
        tags = [t for t in (ex.get("model_tags") or [])
                if t not in tags and not (own_override and t.startswith("Promo:"))] + tags
        override_qty = qty
        alert = alerts.get((r.forecast_date, key))
        nowcast_applied = alert is not None and alert.nowcast_qty > qty
        if nowcast_applied:
            qty = float(alert.nowcast_qty)
            tags.append(f"Intraday Spike: {alert.velocity_ratio:.1f}x expected pace")
        base = float(r.predicted_qty)
        ratio = (qty / base) if base > 0 else None
        out.append({
            "row": r,
            "date": r.forecast_date,
            "menu_item_name": r.menu_item_name,
            "baseline_qty": base,
            "override_qty": round(override_qty, 2),   # after overrides, before any nowcast
            "predicted_qty": round(qty, 2),
            "lower_qty": _scale(r.lower_qty, ratio, round(qty, 2) if r.lower_qty is not None else None),
            "upper_qty": _scale(r.upper_qty, ratio, round(qty, 2) if r.upper_qty is not None else None),
            "daypart_share": share,
            "explanation_tags": tags,
            "velocity_tier": ex.get("velocity_tier"),
            "tier_label": ex.get("tier_label"),
            "quantile_alpha": ex.get("quantile_alpha"),
            "substitution_group": ex.get("substitution_group"),
            "imputed_days": ex.get("imputed_days", 0),
            "override_ids": [o.id for o in matching],
            "velocity_alert_id": alert.id if nowcast_applied else None,
        })
    return out


def effective_servings(db: Session, org_id: int, location_id: int, start: date, end: date) -> List[Tuple[date, str, float]]:
    return [(e["date"], e["menu_item_name"], e["predicted_qty"]) for e in effective_forecasts(db, org_id, location_id, start, end)]


# ---------------------------------------------------------------------------
# Prep list (re)calculation
# ---------------------------------------------------------------------------

def build_prep_plan(db: Session, org_id: int, location_id: int, d: date) -> Optional[dict]:
    """
    (Re)build the prep checklist for date d from effective forecasts. Tasks staff already touched (done, skipped,
    or with an actual quantity) are kept as they are; when the new quantity is higher than what they made, the
    shortfall is reported as a top-up. Returns None when no forecast exists for d. Does not commit.
    """
    eff = effective_forecasts(db, org_id, location_id, d, d)
    if not eff:
        return None
    existing = db.query(PrepTask).filter(
        PrepTask.organization_id == org_id, PrepTask.location_id == location_id, PrepTask.prep_date == d,
    ).all()
    touched = {t.menu_item_name.lower(): t for t in existing
               if t.status != "pending" or t.actual_prepared_qty is not None}
    for t in existing:
        if t.menu_item_name.lower() not in touched:
            db.delete(t)
    db.flush()
    created, top_ups = 0, []
    for e in eff:
        name, qty = e["menu_item_name"], e["predicted_qty"]
        t = touched.get(name.lower())
        if t is not None:
            made = t.actual_prepared_qty if t.actual_prepared_qty is not None else t.planned_qty
            need = math.ceil(qty)
            if t.status != "skipped" and need > (made or 0):
                top_ups.append({"menu_item_name": name, "prepared_qty": made, "needed_qty": need,
                                "top_up_qty": need - (made or 0)})
            continue
        if qty <= 0:
            continue
        db.add(PrepTask(organization_id=org_id, location_id=location_id, prep_date=d, menu_item_name=name,
                        planned_qty=float(math.ceil(qty)), forecast_qty=qty))
        created += 1
    db.flush()
    return {"prep_date": d.isoformat(), "tasks_created": created, "tasks_kept": len(touched), "top_ups": top_ups}


# ---------------------------------------------------------------------------
# Intraday nowcast (pure functions)
# ---------------------------------------------------------------------------

def _hour_weights(start_h: int, end_h: int) -> List[float]:
    n = end_h - start_h
    return [float(min(i + 1, n - i)) for i in range(n)]   # triangular: busiest mid-window


def cumulative_fraction(daypart: str, hour: float) -> float:
    """Share of a daypart's demand expected to have happened by local time `hour` (0-24, may exceed 24 after midnight)."""
    start_h, end_h = DAYPART_WINDOWS.get(daypart, DAYPART_WINDOWS["all_day"])
    if daypart == "late_night" and hour < 6:
        hour += 24                       # 00:00-06:00 belongs to the previous evening's late-night window
    if hour <= start_h:
        return 0.0
    if hour >= end_h:
        return 1.0
    w = _hour_weights(start_h, end_h)
    done = hour - start_h
    full = int(math.floor(done))
    acc = sum(w[:full]) + (done - full) * w[full]
    return acc / sum(w)


@dataclass
class NowcastResult:
    menu_item_name: str
    forecast_qty: float
    sold_so_far: float
    expected_so_far: float
    ratio: Optional[float]
    spike: bool
    current_daypart: Optional[str]
    factor: float = 1.0
    nowcast_qty: Optional[float] = None
    reason: str = ""
    by_daypart: Dict[str, dict] = field(default_factory=dict)


def nowcast_item(name: str, day_qty: float, daypart_share: Optional[Dict[str, float]], sold_so_far: float,
                 hour: float) -> NowcastResult:
    shares = {k: float(v) for k, v in (daypart_share or {}).items() if v} or {"all_day": 1.0}
    total_share = sum(shares.values()) or 1.0
    expected, remaining, frac = 0.0, {}, {}
    for dp, s in shares.items():
        part = day_qty * s / total_share
        f = cumulative_fraction(dp, hour)
        frac[dp] = f
        expected += part * f
        remaining[dp] = part * (1.0 - f)
    in_progress = [dp for dp, f in frac.items() if 0.0 < f < 1.0]
    current = max(in_progress, key=lambda dp: shares[dp]) if in_progress else None
    res = NowcastResult(name, round(day_qty, 2), round(sold_so_far, 2), round(expected, 2),
                        round(sold_so_far / expected, 3) if expected > 0 else None, False, current)
    if expected < MIN_EXPECTED_SO_FAR or sold_so_far < MIN_SOLD_SO_FAR:
        res.reason = "Too early in the day to judge the pace."
        return res
    ratio = sold_so_far / expected
    if ratio < SPIKE_RATIO:
        res.reason = f"Selling at {ratio:.1f}x the expected pace (spike threshold {SPIKE_RATIO}x)."
        return res
    factor = min(ratio, MAX_FACTOR)
    later_factor = 1.0 + (factor - 1.0) * LATER_DAYPART_DAMPING
    nowcast = sold_so_far
    for dp, rem in remaining.items():
        if rem <= 0:
            f_dp = 0.0
        elif frac[dp] > 0.0:
            f_dp = factor          # in progress
        else:
            f_dp = later_factor    # not started yet
        nowcast += rem * f_dp
        res.by_daypart[dp] = {"remaining_forecast": round(rem, 2), "factor": round(f_dp, 3)}
    res.spike, res.factor = True, round(factor, 3)
    res.nowcast_qty = round(max(nowcast, day_qty), 2)
    res.reason = f"Selling at {ratio:.1f}x the expected pace; rest of today scaled by up to {factor:.2f}x."
    return res


def sales_so_far(db: Session, org_id: int, location_id: int, d: date) -> Dict[str, float]:
    rows = db.query(ItemSale.menu_item_name, func.sum(ItemSale.quantity)).filter(
        ItemSale.organization_id == org_id, ItemSale.location_id == location_id, ItemSale.sale_date == d,
    ).group_by(ItemSale.menu_item_name).all()
    out: Dict[str, float] = {}
    for n, q in rows:
        out[n.strip().lower()] = out.get(n.strip().lower(), 0.0) + float(q or 0)
    return out


def local_hour(as_of: datetime) -> float:
    return as_of.hour + as_of.minute / 60.0 + as_of.second / 3600.0


def org_location_ids(db: Session, org_id: int) -> List[int]:
    return [r[0] for r in db.query(Location.id).filter(Location.organization_id == org_id).all()]
