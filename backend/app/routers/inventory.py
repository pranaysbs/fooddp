"""
Inventory management routes.
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app.models.db_models import Inventory, User, Ingredient
from app.middleware import CurrentUser, RoleRequired
from pydantic import BaseModel
from datetime import datetime
import io
import pandas as pd
from app import storage as neon_storage
from app.access import get_location_or_404

router = APIRouter(prefix="/inventory", tags=["inventory"])


class InventoryUpdate(BaseModel):
    """Update inventory stock."""
    current_stock: float
    reorder_level: float
    avg_daily_usage: float


class InventoryOut(BaseModel):
    """Inventory response."""
    id: int
    organization_id: int
    location_id: int
    ingredient_id: int
    current_stock: float
    reorder_level: float
    avg_daily_usage: float
    last_updated: datetime

    class Config:
        from_attributes = True


@router.post("/", response_model=InventoryOut)
def create_inventory(
    location_id: int,
    ingredient_id: int,
    req: InventoryUpdate,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db)
):
    """Create inventory record for an ingredient at a location."""
    get_location_or_404(db, current_user, location_id)
    # Verify ingredient belongs to org
    ingredient = db.query(Ingredient).filter(
        Ingredient.id == ingredient_id,
        Ingredient.organization_id == current_user.organization_id
    ).first()
    
    if not ingredient:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    
    # Check if already exists
    existing = db.query(Inventory).filter(
        Inventory.location_id == location_id,
        Inventory.ingredient_id == ingredient_id
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Inventory record already exists")
    
    inventory = Inventory(
        organization_id=current_user.organization_id,
        location_id=location_id,
        ingredient_id=ingredient_id,
        **req.model_dump()
    )
    db.add(inventory)
    db.commit()
    db.refresh(inventory)
    return inventory


@router.get("/location/{location_id}", response_model=List[InventoryOut])
def get_location_inventory(
    location_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Get all inventory items for a location."""
    get_location_or_404(db, current_user, location_id)
    return db.query(Inventory).filter(
        Inventory.organization_id == current_user.organization_id,
        Inventory.location_id == location_id
    ).all()


@router.get("/location/{location_id}/low-stock", response_model=List[InventoryOut])
def get_low_stock(
    location_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Get low stock items (current < reorder level)."""
    return db.query(Inventory).filter(
        Inventory.organization_id == current_user.organization_id,
        Inventory.location_id == location_id,
        Inventory.current_stock < Inventory.reorder_level
    ).all()


@router.put("/{inventory_id}", response_model=InventoryOut)
def update_inventory(
    inventory_id: int,
    req: InventoryUpdate,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager", "kitchen_staff")),
    db: Session = Depends(get_db)
):
    """Update inventory stock levels."""
    inventory = db.query(Inventory).filter(
        Inventory.id == inventory_id,
        Inventory.organization_id == current_user.organization_id
    ).first()
    
    if not inventory:
        raise HTTPException(status_code=404, detail="Inventory record not found")
    
    inventory.current_stock = req.current_stock
    inventory.reorder_level = req.reorder_level
    inventory.avg_daily_usage = req.avg_daily_usage
    inventory.last_updated = datetime.utcnow()
    
    db.commit()
    db.refresh(inventory)
    return inventory


@router.get("/{inventory_id}/days-remaining")
def get_days_remaining(
    inventory_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Calculate days of stock remaining."""
    inventory = db.query(Inventory).filter(
        Inventory.id == inventory_id,
        Inventory.organization_id == current_user.organization_id
    ).first()
    
    if not inventory:
        raise HTTPException(status_code=404, detail="Inventory record not found")
    
    if inventory.avg_daily_usage <= 0:
        return {"days_remaining": None, "message": "Unknown daily usage"}
    
    days = inventory.current_stock / inventory.avg_daily_usage
    return {
        "days_remaining": round(days, 1),
        "status": "critical" if days < 1 else "low" if days < 3 else "healthy"
    }


# ─── Schemas for upload response ─────────────────────────────────────────────

class IngredientUploadRow(BaseModel):
    """One row parsed from the uploaded file."""
    name: str
    unit: str
    current_stock: float
    reorder_level: float
    avg_daily_usage: float
    unit_cost: Optional[float] = None
    supplier: Optional[str] = None

class UploadResult(BaseModel):
    """Response after bulk inventory upload."""
    rows_parsed: int
    rows_saved: int
    errors: List[str]
    waste_savings_estimate: dict


# ─── Expected CSV/XLSX columns (case-insensitive) ────────────────────────────
REQUIRED_COLS = {"name", "unit", "current_stock", "reorder_level", "avg_daily_usage"}
OPTIONAL_COLS = {"unit_cost", "supplier"}

_DEMAND_REDUCTION_RATE = 0.25   # AI prediction reduces over-stocking by ~25 %
_AVG_INGREDIENT_COST   = 5.0    # $/unit fallback when unit_cost is absent


def _parse_file(contents: bytes, filename: str) -> pd.DataFrame:
    """Parse CSV or XLSX bytes into a DataFrame."""
    fname_lower = filename.lower()
    if fname_lower.endswith(".xlsx") or fname_lower.endswith(".xls"):
        df = pd.read_excel(io.BytesIO(contents))
    elif fname_lower.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(contents))
    else:
        raise ValueError("Unsupported file type. Upload a .csv or .xlsx file.")
    # Normalise column names to lowercase, strip whitespace
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _estimate_savings(rows: List[IngredientUploadRow]) -> dict:
    """
    Rough waste-savings estimate based on uploaded inventory.
    
    Logic:
    - Excess stock = max(0, current_stock - reorder_level) per ingredient
    - Cost of excess = excess * unit_cost (or fallback)
    - Savings = cost_of_excess * reduction_rate  (AI reduces over-purchasing)
    """
    total_excess_units = 0.0
    total_excess_cost  = 0.0
    items_at_risk      = 0

    for row in rows:
        excess = max(0.0, row.current_stock - row.reorder_level)
        if excess > 0:
            items_at_risk += 1
            total_excess_units += excess
            cost = (row.unit_cost or _AVG_INGREDIENT_COST) * excess
            total_excess_cost += cost

    estimated_savings = round(total_excess_cost * _DEMAND_REDUCTION_RATE, 2)
    waste_units_saved = round(total_excess_units * _DEMAND_REDUCTION_RATE, 2)

    return {
        "items_at_risk": items_at_risk,
        "total_excess_stock_units": round(total_excess_units, 2),
        "estimated_cost_at_risk": round(total_excess_cost, 2),
        "estimated_savings_usd": estimated_savings,
        "waste_units_potentially_saved": waste_units_saved,
        "reduction_rate_pct": int(_DEMAND_REDUCTION_RATE * 100),
        "note": (
            f"With AI demand prediction, you could reduce over-stocking by "
            f"~{int(_DEMAND_REDUCTION_RATE * 100)}%, saving an estimated "
            f"${estimated_savings:,.2f} and {waste_units_saved} units of waste."
        ),
    }


@router.post("/upload", response_model=UploadResult)
async def upload_inventory_csv(
    location_id: int = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db),
):
    """
    Bulk-upload inventory from a CSV or XLSX file.

    Expected columns (case-insensitive):
      name, unit, current_stock, reorder_level, avg_daily_usage
    Optional columns:
      unit_cost, supplier

    Returns parsed rows, save results, and a waste-savings estimate
    based on current stock vs reorder levels.
    """
    get_location_or_404(db, current_user, location_id)
    contents = await file.read()
    from app.uploads import check_upload_size
    check_upload_size(contents)
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    # Archive the raw upload to Neon Object Storage (best-effort)
    _ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    _storage_key = f"uploads/inventory/org-{current_user.organization_id}/{_ts}_{file.filename}"
    neon_storage.upload_file(_storage_key, contents, content_type=file.content_type or "application/octet-stream")

    # ── Parse file ──────────────────────────────────────────────────────────
    try:
        df = _parse_file(contents, file.filename or "upload.csv")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse file: {exc}")

    missing = REQUIRED_COLS - set(df.columns)
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Missing required columns: {', '.join(sorted(missing))}. "
                   f"Found: {', '.join(df.columns.tolist())}",
        )

    rows_parsed = len(df)
    saved_rows: List[IngredientUploadRow] = []
    errors: List[str] = []

    for i, row in df.iterrows():
        row_num = i + 2  # 1-indexed, header is row 1
        try:
            name            = str(row["name"]).strip()
            unit            = str(row["unit"]).strip()
            current_stock   = float(row["current_stock"])
            reorder_level   = float(row["reorder_level"])
            avg_daily_usage = float(row["avg_daily_usage"])
            unit_cost       = float(row["unit_cost"]) if "unit_cost" in df.columns and pd.notna(row.get("unit_cost")) else None
            supplier        = str(row["supplier"]).strip() if "supplier" in df.columns and pd.notna(row.get("supplier")) else None

            if not name:
                errors.append(f"Row {row_num}: name is empty.")
                continue

            # Upsert Ingredient
            ingredient = db.query(Ingredient).filter(
                Ingredient.organization_id == current_user.organization_id,
                Ingredient.name == name,
            ).first()

            if not ingredient:
                ingredient = Ingredient(
                    organization_id=current_user.organization_id,
                    name=name,
                    unit=unit,
                    unit_cost=unit_cost,
                    supplier=supplier,
                )
                db.add(ingredient)
                db.flush()  # get ingredient.id
            else:
                # update cost/supplier if provided
                if unit_cost is not None:
                    ingredient.unit_cost = unit_cost
                if supplier is not None:
                    ingredient.supplier = supplier

            # Upsert Inventory
            inv = db.query(Inventory).filter(
                Inventory.location_id    == location_id,
                Inventory.ingredient_id == ingredient.id,
            ).first()

            if inv:
                inv.current_stock   = current_stock
                inv.reorder_level   = reorder_level
                inv.avg_daily_usage = avg_daily_usage
                inv.last_updated    = datetime.utcnow()
            else:
                inv = Inventory(
                    organization_id = current_user.organization_id,
                    location_id     = location_id,
                    ingredient_id   = ingredient.id,
                    current_stock   = current_stock,
                    reorder_level   = reorder_level,
                    avg_daily_usage = avg_daily_usage,
                )
                db.add(inv)

            saved_rows.append(IngredientUploadRow(
                name=name,
                unit=unit,
                current_stock=current_stock,
                reorder_level=reorder_level,
                avg_daily_usage=avg_daily_usage,
                unit_cost=unit_cost,
                supplier=supplier,
            ))

        except Exception as exc:
            errors.append(f"Row {row_num}: {exc}")

    db.commit()

    return UploadResult(
        rows_parsed=rows_parsed,
        rows_saved=len(saved_rows),
        errors=errors,
        waste_savings_estimate=_estimate_savings(saved_rows),
    )
