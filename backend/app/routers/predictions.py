from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from datetime import date, timedelta
import pandas as pd

from app.database import get_db
from app.schemas.schemas import PredictionRequest, PredictionResponse
from app.models.db_models import MealLog, Prediction, User
from app.ml.model import predict, count_to_quantities, train_model
from app.ml.features import build_features
from app.middleware import CurrentUser, TenantAware

router = APIRouter(prefix="/predictions", tags=["predictions"])


def _get_lag_features(db: Session, meal_type: str, organization_id: int):
    """Fetch the last 10 actual counts for lag/rolling features."""
    logs = (
        db.query(MealLog)
        .filter(
            MealLog.meal_type == meal_type,
            MealLog.actual_count.isnot(None),
            MealLog.organization_id == organization_id
        )
        .order_by(MealLog.date.desc())
        .limit(10)
        .all()
    )
    counts = [l.actual_count for l in logs]
    if not counts:
        return None, None, None
    lag_1 = counts[0]
    lag_7 = counts[6] if len(counts) > 6 else counts[-1]
    rolling_7 = sum(counts[:7]) / min(7, len(counts))
    return lag_1, lag_7, rolling_7


@router.post("/", response_model=PredictionResponse)
def make_prediction(
    req: PredictionRequest,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Generate demand prediction for a specific meal."""
    from app.access import get_location_or_404
    get_location_or_404(db, current_user, req.location_id)
    # A date on the account's own holiday calendar (Indian festivals for India, US holidays for the US)
    # counts as a holiday even if the box wasn't ticked.
    from app.markets import holiday_name, org_market
    holiday = holiday_name(req.date, org_market(db, current_user.organization_id))
    is_holiday = bool(req.is_holiday or holiday)
    lag_1, lag_7, rolling_7 = _get_lag_features(db, req.meal_type, current_user.organization_id)
    features = build_features(
        req.date, req.meal_type, is_holiday, req.has_event,
        req.weather, lag_1, lag_7, rolling_7,
    )
    count, confidence, model_source = predict(features, org_id=current_user.organization_id)
    quantities = count_to_quantities(count, req.meal_type)

    pred = Prediction(
        organization_id=current_user.organization_id,
        location_id=req.location_id,
        prediction_date=req.date,
        meal_type=req.meal_type,
        predicted_count=count,
        confidence_score=confidence,
        **quantities,
    )
    db.add(pred)
    db.commit()
    db.refresh(pred)

    return PredictionResponse(
        prediction_date=req.date,
        meal_type=req.meal_type,
        predicted_count=count,
        confidence_score=confidence,
        model_source=model_source,
        is_holiday=is_holiday,
        holiday_name=holiday,
        **quantities,
    )


@router.get("/upcoming")
def upcoming_predictions(
    location_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Generate predictions for all three meals tomorrow."""
    from app.access import get_location_or_404
    get_location_or_404(db, current_user, location_id)
    tomorrow = date.today() + timedelta(days=1)
    from app.markets import holiday_name, org_market
    holiday = holiday_name(tomorrow, org_market(db, current_user.organization_id))
    results = []
    for meal in ["breakfast", "lunch", "dinner"]:
        lag_1, lag_7, rolling_7 = _get_lag_features(db, meal, current_user.organization_id)
        features = build_features(
            tomorrow, meal, bool(holiday), False, "clear", lag_1, lag_7, rolling_7
        )
        count, confidence, _ = predict(features, org_id=current_user.organization_id)
        quantities = count_to_quantities(count, meal)
        
        pred = Prediction(
            organization_id=current_user.organization_id,
            location_id=location_id,
            prediction_date=tomorrow,
            meal_type=meal,
            predicted_count=count,
            confidence_score=confidence,
            **quantities,
        )
        db.add(pred)
        db.flush()
        
        results.append({
            "id": pred.id,
            "prediction_date": tomorrow.isoformat(),
            "meal_type": meal,
            "predicted_count": count,
            "confidence_score": confidence,
            **quantities,
        })
    
    db.commit()
    return results


def _do_retrain(organization_id: int, db: Session):
    """Pull all meal logs for the org and retrain the model."""
    meals = (
        db.query(MealLog)
        .filter(
            MealLog.organization_id == organization_id,
            MealLog.actual_count.isnot(None),
        )
        .order_by(MealLog.date)
        .all()
    )
    if len(meals) < 10:
        return {"status": "skipped", "reason": f"Need at least 10 records, have {len(meals)}"}

    df = pd.DataFrame([
        {
            "date": m.date,
            "meal_type": m.meal_type,
            "day_of_week": m.day_of_week if m.day_of_week is not None else m.date.weekday(),
            "is_holiday": int(m.is_holiday or 0),
            "has_event": int(m.has_event or 0),
            "weather": m.weather or "clear",
            "actual_count": m.actual_count,
        }
        for m in meals
    ])
    _, mae = train_model(df, org_id=organization_id)
    return {"status": "ok", "records_used": len(meals), "mae": round(mae, 1)}


@router.post("/retrain")
def retrain_model(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """Retrain the ML model on the organisation's real meal-log data."""
    result = _do_retrain(current_user.organization_id, db)
    return result
