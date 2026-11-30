"""
Quick daily entry for mobile/fast data input.
Targets: <60 seconds to enter today's data.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import date
from typing import Optional, List
from pydantic import BaseModel
from app.database import get_db
from app.models.db_models import MealLog, User, Prediction, MenuItem, Menu, Location
from app.middleware import CurrentUser
from app.ml.model import predict, count_to_quantities
from app.ml.features import build_features
import pandas as pd

router = APIRouter(prefix="/quick-entry", tags=["quick-entry"])


class QuickEntryRequest(BaseModel):
    """Minimal quick entry request."""
    location_id: Optional[int] = None
    meal: str  # breakfast, lunch, dinner
    expected_customers: int
    actual_customers: int
    menu_item: Optional[str] = None
    special_event: str = "none"  # none, wedding, corporate, festival, etc.
    weather: str = "clear"  # auto-filled in frontend
    notes: str = ""


class PreparationItem(BaseModel):
    name: str
    category: str = "main"
    servings: int
    quantity_lbs: float
    display_value: str
    icon: str = "🍽️"


class QuickEntryResponse(BaseModel):
    """Quick entry response with prediction."""
    meal_log_id: int
    prediction_id: int
    expected_customers: int
    actual_customers: int
    predicted_count: int
    confidence: float
    preparation: dict  # {main_lbs, side_lbs, starch_lbs}
    preparation_items: List[PreparationItem] = []
    message: str


def get_dish_icon(name: str, category: str = "") -> str:
    n = (name or "").lower()
    c = (category or "").lower()
    if any(w in n for w in ["burrito", "wrap"]): return "🌯"
    if any(w in n for w in ["taco", "quesadilla", "fajita"]): return "🌮"
    if any(w in n for w in ["pizza"]): return "🍕"
    if any(w in n for w in ["burger", "slider"]): return "🍔"
    if any(w in n for w in ["steak", "beef", "ribeye", "brisket"]): return "🥩"
    if any(w in n for w in ["chicken", "wings", "poultry", "turkey"]): return "🍗"
    if any(w in n for w in ["fries", "potato", "chips", "wedges"]): return "🍟"
    if any(w in n for w in ["pasta", "spaghetti", "noodle", "alfredo", "penne", "lasagna"]): return "🍝"
    if any(w in n for w in ["salad", "greens", "caesar"]): return "🥗"
    if any(w in n for w in ["soup", "chili", "chowder", "broth", "ramen"]): return "🍲"
    if any(w in n for w in ["sandwich", "sub", "panini", "toast"]): return "🥪"
    if any(w in n for w in ["rice", "biryani", "fried rice", "pilaf", "bowl"]): return "🍚"
    if any(w in n for w in ["fish", "salmon", "shrimp", "seafood", "tuna"]): return "🍤"
    if any(w in n for w in ["curry", "stew", "tikka"]): return "🍛"
    if any(w in n for w in ["pancake", "waffle"]): return "🥞"
    if any(w in n for w in ["egg", "omelette"]): return "🍳"
    if any(w in n for w in ["dessert", "cake", "cookie", "pie", "brownie"]): return "🍰"
    if any(w in n for w in ["coffee", "latte"]): return "☕"
    if any(w in n for w in ["juice", "smoothie", "drink", "beverage"]): return "🥤"
    if c in ("beverage", "drink"): return "🥤"
    if c in ("dessert", "sweet"): return "🍰"
    if c in ("side", "appetizer"): return "🍟"
    if c in ("salad",): return "🥗"
    return "🍽️"


def _calculate_preparation_items(
    db: Session,
    organization_id: int,
    predicted_count: int,
    location_id: Optional[int] = None,
    selected_item: Optional[str] = None
) -> List[PreparationItem]:
    # 1. Fetch menu items for this organization & location
    menu_items = (
        db.query(MenuItem)
        .join(Menu, MenuItem.menu_id == Menu.id)
        .filter(
            Menu.organization_id == organization_id,
            (Menu.location_id == location_id) | (Menu.location_id.is_(None))
        )
        .all()
    )

    if not menu_items:
        menu_items = (
            db.query(MenuItem)
            .join(Menu, MenuItem.menu_id == Menu.id)
            .filter(Menu.organization_id == organization_id)
            .all()
        )

    if selected_item and menu_items:
        matching = [it for it in menu_items if it.dish_name.strip().lower() == selected_item.strip().lower()]
        if matching:
            menu_items = matching

    prep_items: List[PreparationItem] = []

    if menu_items:
        mains = [it for it in menu_items if (it.category or "main").lower() in ("main", "entree", "entrees")]
        sides = [it for it in menu_items if (it.category or "").lower() in ("side", "sides", "appetizer", "appetizers")]
        desserts = [it for it in menu_items if (it.category or "").lower() in ("dessert", "desserts")]
        beverages = [it for it in menu_items if (it.category or "").lower() in ("beverage", "beverages", "drink", "drinks")]
        others = [it for it in menu_items if it not in mains and it not in sides and it not in desserts and it not in beverages]

        num_mains = max(1, len(mains) + len(others))
        num_sides = max(1, len(sides))
        num_desserts = max(1, len(desserts))
        num_beverages = max(1, len(beverages))

        for it in menu_items:
            cat = (it.category or "main").lower()
            if cat in ("main", "entree", "entrees") or it in others:
                servings = max(1, round(predicted_count / num_mains))
                default_lbs = 0.55
            elif cat in ("side", "sides", "appetizer", "appetizers"):
                servings = max(1, round((predicted_count * 0.7) / num_sides))
                default_lbs = 0.25
            elif cat in ("dessert", "desserts"):
                servings = max(1, round((predicted_count * 0.35) / num_desserts))
                default_lbs = 0.20
            elif cat in ("beverage", "beverages", "drink", "drinks"):
                servings = max(1, round((predicted_count * 0.8) / num_beverages))
                default_lbs = 0.50
            else:
                servings = max(1, round(predicted_count / len(menu_items)))
                default_lbs = 0.40

            sz = it.serving_size or 0.0
            if sz > 30:  # grams
                weight_lbs = round(servings * (sz / 453.592), 1)
            elif sz > 0:  # oz
                weight_lbs = round(servings * (sz / 16.0), 1)
            else:
                weight_lbs = round(servings * default_lbs, 1)

            prep_items.append(PreparationItem(
                name=it.dish_name,
                category=it.category or "main",
                servings=servings,
                quantity_lbs=weight_lbs,
                display_value=f"{weight_lbs:.1f} lbs",
                icon=get_dish_icon(it.dish_name, it.category or "main"),
            ))
    else:
        # Check logged dishes in MealLog
        logged_dishes = (
            db.query(MealLog.menu_item)
            .filter(
                MealLog.organization_id == organization_id,
                MealLog.menu_item.isnot(None),
                MealLog.menu_item != ""
            )
            .distinct()
            .limit(5)
            .all()
        )
        dish_names = [d[0] for d in logged_dishes if d[0]]
        if selected_item and selected_item not in dish_names:
            dish_names.insert(0, selected_item)

        if dish_names:
            for dish in dish_names:
                servings = max(1, round(predicted_count / len(dish_names)))
                weight_lbs = round(servings * 0.55, 1)
                prep_items.append(PreparationItem(
                    name=dish,
                    category="main",
                    servings=servings,
                    quantity_lbs=weight_lbs,
                    display_value=f"{weight_lbs:.1f} lbs",
                    icon=get_dish_icon(dish, "main"),
                ))
        else:
            main_lbs = round(predicted_count * 0.55, 1)
            side_lbs = round(predicted_count * 0.26, 1)
            starch_lbs = round(predicted_count * 0.15, 1)
            prep_items = [
                PreparationItem(name="Main Entrees", category="main", servings=predicted_count, quantity_lbs=main_lbs, display_value=f"{main_lbs:.1f} lbs", icon="🍲"),
                PreparationItem(name="Side Dishes", category="side", servings=round(predicted_count * 0.7), quantity_lbs=side_lbs, display_value=f"{side_lbs:.1f} lbs", icon="🥗"),
                PreparationItem(name="Bread / Starches", category="side", servings=round(predicted_count * 0.8), quantity_lbs=starch_lbs, display_value=f"{starch_lbs:.1f} lbs", icon="🥖"),
            ]

    return prep_items


@router.post("/", response_model=QuickEntryResponse)
def quick_entry(
    req: QuickEntryRequest,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """
    Fast data entry: record expected/actual customers and get prep recommendation.
    
    Process:
    1. Record meal log
    2. Generate prediction
    3. Convert to quantities
    4. Calculate preparation for user's actual menu items
    5. Return all in one response
    
    Optimized for mobile: <60 seconds
    """
    today = date.today()
    d = pd.Timestamp(today)
    
    # Resolve location_id if omitted (a supplied one must be accessible to this user)
    loc_id = req.location_id
    if loc_id:
        from app.access import get_location_or_404
        get_location_or_404(db, current_user, loc_id)
    if not loc_id:
        found_loc = db.query(Location).filter(Location.organization_id == current_user.organization_id).first()
        loc_id = found_loc.id if found_loc else 1

    # Create meal log
    meal_log = MealLog(
        organization_id=current_user.organization_id,
        location_id=loc_id,
        date=today,
        meal_type=req.meal,
        day_of_week=d.dayofweek,
        is_holiday=False,
        has_event=(req.special_event != "none"),
        event_type=req.special_event if req.special_event != "none" else None,
        weather=req.weather,
        menu_item=req.menu_item if req.menu_item else None,
        predicted_count=req.expected_customers,
        actual_count=req.actual_customers,
        main_prepared_lbs=0,   # prep tracked via preparation_items
        side_prepared_lbs=0,
        starch_prepared_lbs=0,
    )
    db.add(meal_log)
    db.flush()
    
    # Generate prediction for actual customers (for next time)
    from app.routers.predictions import _get_lag_features
    lag_1, lag_7, rolling_7 = _get_lag_features(db, req.meal, current_user.organization_id)
    
    features = build_features(
        today,
        req.meal,
        is_holiday=False,
        has_event=(req.special_event != "none"),
        weather=req.weather,
        lag_1=lag_1,
        lag_7=lag_7,
        rolling_7=rolling_7,
    )
    
    predicted_count, confidence, _ = predict(features, org_id=current_user.organization_id)
    quantities = count_to_quantities(predicted_count, req.meal)
    
    # Create prediction
    prediction = Prediction(
        organization_id=current_user.organization_id,
        location_id=loc_id,
        prediction_date=today,
        meal_type=req.meal,
        predicted_count=predicted_count,
        confidence_score=confidence,
        **quantities,
    )
    db.add(prediction)
    db.commit()
    
    # Auto-retrain when we hit milestones (30, 60, 100, 150+ records)
    try:
        total_logs = db.query(MealLog).filter(
            MealLog.organization_id == current_user.organization_id,
            MealLog.actual_count.isnot(None),
        ).count()
        if total_logs in (30, 60, 100, 150, 200, 300) or (total_logs > 300 and total_logs % 100 == 0):
            from app.routers.predictions import _do_retrain
            _do_retrain(current_user.organization_id, db)
    except Exception:
        pass  # Never fail a quick entry because of retrain
    
    # Calculate preparation items tailored to user's actual menu items
    prep_items = _calculate_preparation_items(
        db=db,
        organization_id=current_user.organization_id,
        location_id=loc_id,
        predicted_count=predicted_count,
        selected_item=req.menu_item,
    )

    # Calculate variance
    variance = req.actual_customers - req.expected_customers
    variance_pct = (variance / req.expected_customers * 100) if req.expected_customers > 0 else 0
    
    # Generate message
    if abs(variance) <= 5:
        message = "✓ Demand estimate was accurate"
    elif variance > 0:
        message = f"📈 More demand than expected (+{variance}, +{variance_pct:.0f}%)"
    else:
        message = f"📉 Less demand than expected ({variance}, {variance_pct:.0f}%)"
    
    return QuickEntryResponse(
        meal_log_id=meal_log.id,
        prediction_id=prediction.id,
        expected_customers=req.expected_customers,
        actual_customers=req.actual_customers,
        predicted_count=predicted_count,
        confidence=confidence,
        preparation=quantities,
        preparation_items=prep_items,
        message=message,
    )


@router.get("/today/{location_id}")
def get_today_summary(
    location_id: Optional[int] = None,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Get quick summary for today at a location."""
    from app.access import get_location_or_404
    get_location_or_404(db, current_user, location_id)
    today = date.today()
    
    meals = db.query(MealLog).filter(
        MealLog.organization_id == current_user.organization_id,
        MealLog.location_id == location_id,
        MealLog.date == today,
    ).all()
    
    predictions = db.query(Prediction).filter(
        Prediction.organization_id == current_user.organization_id,
        Prediction.location_id == location_id,
        Prediction.prediction_date == today,
    ).all()
    
    return {
        "date": today.isoformat(),
        "location_id": location_id,
        "meal_count": len(meals),
        "prediction_count": len(predictions),
        "meals": [
            {
                "meal_type": m.meal_type,
                "expected": m.predicted_count,
                "actual": m.actual_count,
                "recorded": m.actual_count is not None
            }
            for m in meals
        ],
        "predictions": [
            {
                "meal_type": p.meal_type,
                "predicted_count": p.predicted_count,
                "confidence": p.confidence_score
            }
            for p in predictions
        ]
    }
