from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date, timedelta

from app.database import get_db
from app.models.db_models import MealLog, MenuItem, Menu, User
from app.middleware import CurrentUser

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats")
def dashboard_stats(
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    org_id = current_user.organization_id

    total = (
        db.query(func.count(MealLog.id))
        .filter(MealLog.organization_id == org_id)
        .scalar() or 0
    )
    avg_waste = (
        db.query(func.avg(MealLog.total_waste_lbs))
        .filter(MealLog.organization_id == org_id)
        .scalar() or 0.0
    )

    # Weekly waste — last 7 days
    seven_days_ago = date.today() - timedelta(days=7)
    weekly_rows = (
        db.query(MealLog.date, func.sum(MealLog.total_waste_lbs))
        .filter(
            MealLog.organization_id == org_id,
            MealLog.date >= seven_days_ago,
        )
        .group_by(MealLog.date)
        .order_by(MealLog.date)
        .all()
    )
    weekly_waste = [{"date": str(r[0]), "waste_lbs": round(r[1] or 0, 1)} for r in weekly_rows]

    # Top 5 menu items by average demand
    popular_rows = (
        db.query(MealLog.menu_item, func.avg(MealLog.actual_count).label("avg_count"))
        .filter(
            MealLog.organization_id == org_id,
            MealLog.menu_item.isnot(None),
        )
        .group_by(MealLog.menu_item)
        .order_by(func.avg(MealLog.actual_count).desc())
        .limit(5)
        .all()
    )
    popular_items = [{"item": r[0], "avg_demand": int(r[1] or 0)} for r in popular_rows]

    # Waste reduction — compare first half vs second half of all records
    waste_vals = [
        r[0]
        for r in (
            db.query(MealLog.total_waste_lbs)
            .filter(MealLog.organization_id == org_id)
            .order_by(MealLog.date)
            .all()
        )
        if r[0] is not None
    ]
    if len(waste_vals) >= 10:
        mid = len(waste_vals) // 2
        first_avg = sum(waste_vals[:mid]) / mid
        second_avg = sum(waste_vals[mid:]) / (len(waste_vals) - mid)
        # Reduction as a fraction (0.0–1.0), not a percentage
        reduction_pct = max(0.0, (first_avg - second_avg) / (first_avg + 1e-5) * 100)
        # Waste lbs saved = (first_avg - second_avg) × number of periods
        waste_lbs_saved = max(0.0, (first_avg - second_avg) * (len(waste_vals) - mid))
    else:
        reduction_pct = 0.0
        waste_lbs_saved = 0.0

    # Blended food-cost estimate (~$3.50/lb in the US, ~₹180/kg in India), in the organization's currency
    from app.markets import estimate_rate_per_lb, market_info, org_market
    market = org_market(db, org_id)
    money_saved = round(waste_lbs_saved * estimate_rate_per_lb(market, "blended"), 2)

    return {
        "currency": market_info(market)["currency"],
        "total_meals_logged": total,
        "avg_waste_lbs": round(float(avg_waste), 2),
        "waste_reduction_pct": round(reduction_pct, 1),
        "total_money_saved": money_saved,
        "weekly_waste": weekly_waste,
        "popular_items": popular_items,
    }


@router.get("/history")
def meal_history(
    days: int = 30,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    since = date.today() - timedelta(days=days)
    logs = (
        db.query(MealLog)
        .filter(
            MealLog.organization_id == current_user.organization_id,
            MealLog.date >= since,
        )
        .order_by(MealLog.date.desc())
        .limit(300)
        .all()
    )
    return [
        {
            "id": l.id,
            "date": str(l.date),
            "meal_type": l.meal_type,
            "actual_count": l.actual_count,
            "predicted_count": l.predicted_count,
            "total_waste_lbs": l.total_waste_lbs,
            "menu_item": l.menu_item,
        }
        for l in logs
    ]


@router.get("/top-menu-items")
def top_menu_items(
    limit: int = 3,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """
    Return the most frequently logged menu items for this org.
    Source 1: MealLog.menu_item (free-text entered during meal logging).
    Source 2: MenuItem.dish_name from the org's formal menus.
    Merges both, ranked by frequency, returns top `limit` names.
    """
    org_id = current_user.organization_id

    # Frequency from meal logs (free-text)
    log_rows = (
        db.query(MealLog.menu_item, func.count(MealLog.id).label("cnt"))
        .filter(
            MealLog.organization_id == org_id,
            MealLog.menu_item.isnot(None),
            MealLog.menu_item != "",
        )
        .group_by(MealLog.menu_item)
        .order_by(func.count(MealLog.id).desc())
        .all()
    )
    freq: dict[str, int] = {r[0]: r[1] for r in log_rows}

    # Supplement with formal menu items (each counts as 1 if not already in logs)
    menu_rows = (
        db.query(MenuItem.dish_name)
        .join(Menu, MenuItem.menu_id == Menu.id)
        .filter(Menu.organization_id == org_id)
        .all()
    )
    for (dish,) in menu_rows:
        if dish and dish not in freq:
            freq[dish] = 0

    top = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [{"name": name, "count": count} for name, count in top]
