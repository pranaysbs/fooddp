"""
Menu and recipe management routes.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.db_models import Menu, MenuItem, Recipe, Ingredient, User
from app.schemas.menu import MenuCreate, MenuOut, MenuItemCreate, MenuItemOut, IngredientCreate, IngredientOut
from app.middleware import CurrentUser, RoleRequired

router = APIRouter(prefix="/menu", tags=["menu"])


@router.post("/", response_model=MenuOut)
def create_menu(
    req: MenuCreate,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db)
):
    """Create a menu for a location."""
    from app.access import get_location_or_404
    get_location_or_404(db, current_user, req.location_id)
    menu = Menu(
        organization_id=current_user.organization_id,
        location_id=req.location_id,
        name=req.name,
    )
    db.add(menu)
    db.flush()
    
    # Add menu items
    for item_req in req.items:
        item = MenuItem(
            menu_id=menu.id,
            **item_req.model_dump(exclude={"recipes"})
        )
        db.add(item)
        db.flush()
        
        # Add recipes/ingredients
        for recipe_req in item_req.recipes:
            recipe = Recipe(
                menu_item_id=item.id,
                **recipe_req.model_dump()
            )
            db.add(recipe)
    
    db.commit()
    db.refresh(menu)
    return menu


@router.post("/ingredients", response_model=IngredientOut)
def create_ingredient(
    req: IngredientCreate,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db)
):
    """Create an ingredient for the organization. A name that already exists (any case) returns the existing
    ingredient instead of a duplicate; a missing cost on it is filled in from this request."""
    from sqlalchemy import func as sa_func
    existing = db.query(Ingredient).filter(
        Ingredient.organization_id == current_user.organization_id,
        sa_func.lower(Ingredient.name) == (req.name or "").strip().lower(),
    ).first()
    if existing:
        if not existing.unit_cost and getattr(req, "unit_cost", None):
            existing.unit_cost = req.unit_cost
            db.commit()
            db.refresh(existing)
        return existing
    ingredient = Ingredient(
        organization_id=current_user.organization_id,
        **req.model_dump()
    )
    db.add(ingredient)
    db.commit()
    db.refresh(ingredient)
    return ingredient


@router.get("/ingredients", response_model=list[IngredientOut])
def list_ingredients(
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """List all ingredients for the organization."""
    return db.query(Ingredient).filter(
        Ingredient.organization_id == current_user.organization_id
    ).all()


@router.get("/{location_id}", response_model=list[MenuOut])
def get_location_menus(
    location_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db)
):
    """Get all menus for a location."""
    menus = db.query(Menu).filter(
        Menu.organization_id == current_user.organization_id,
        Menu.location_id == location_id
    ).all()
    return menus


@router.post("/items/{menu_id}", response_model=MenuItemOut)
def add_menu_item(
    menu_id: int,
    req: MenuItemCreate,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db)
):
    """Add an item to a menu."""
    menu = db.query(Menu).filter(
        Menu.id == menu_id,
        Menu.organization_id == current_user.organization_id
    ).first()
    
    if not menu:
        raise HTTPException(status_code=404, detail="Menu not found")
    
    item = MenuItem(
        menu_id=menu_id,
        **req.model_dump(exclude={"recipes"})
    )
    db.add(item)
    db.flush()
    
    for recipe_req in req.recipes:
        recipe = Recipe(
            menu_item_id=item.id,
            **recipe_req.model_dump()
        )
        db.add(recipe)
    
    db.commit()
    db.refresh(item)
    return item


# ---------------------------------------------------------------------------
# Recipe and ingredient editing
# ---------------------------------------------------------------------------
from typing import List as _List
from app.schemas.menu import MenuItemUpdate, RecipeCreate, RecipeOut, normalize_group
from app.units import dimension, normalize_unit


def _owned_item(db: Session, user: User, item_id: int) -> MenuItem:
    item = (
        db.query(MenuItem).join(Menu, MenuItem.menu_id == Menu.id)
        .filter(MenuItem.id == item_id, Menu.organization_id == user.organization_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    return item


@router.get("/location/{location_id}/items", response_model=list[MenuItemOut])
def list_location_items(
    location_id: int,
    current_user: User = Depends(CurrentUser()),
    db: Session = Depends(get_db),
):
    """All menu items (with recipes) on this location's menus."""
    return (
        db.query(MenuItem).join(Menu, MenuItem.menu_id == Menu.id)
        .filter(Menu.organization_id == current_user.organization_id, Menu.location_id == location_id)
        .order_by(MenuItem.dish_name).all()
    )


@router.put("/items/{item_id}", response_model=MenuItemOut)
def update_menu_item(
    item_id: int,
    req: MenuItemUpdate,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db),
):
    """Change menu item fields, e.g. the substitution group. Only fields sent in the body are changed."""
    item = _owned_item(db, current_user, item_id)
    data = req.model_dump(exclude_unset=True)
    if "substitution_group" in data:
        data["substitution_group"] = normalize_group(data["substitution_group"])
    if "dish_name" in data:
        data["dish_name"] = (data["dish_name"] or "").strip() or item.dish_name
    for k, v in data.items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


@router.put("/items/{item_id}/recipes", response_model=_List[RecipeOut])
def replace_recipe(
    item_id: int,
    lines: _List[RecipeCreate],
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db),
):
    """Replace all recipe lines for a menu item."""
    item = _owned_item(db, current_user, item_id)
    for line in lines:
        if line.ingredient_id is not None:
            ok = db.query(Ingredient).filter(
                Ingredient.id == line.ingredient_id,
                Ingredient.organization_id == current_user.organization_id,
            ).first()
            if not ok:
                raise HTTPException(status_code=404, detail=f"Ingredient {line.ingredient_id} not found")
        if dimension(line.unit) is None:
            raise HTTPException(status_code=400, detail=f"Unknown unit '{line.unit}' for {line.ingredient_name}")
    db.query(Recipe).filter(Recipe.menu_item_id == item.id).delete(synchronize_session=False)
    for line in lines:
        data = line.model_dump()
        data["unit"] = normalize_unit(data["unit"])
        db.add(Recipe(menu_item_id=item.id, **data))
    db.commit()
    return db.query(Recipe).filter(Recipe.menu_item_id == item.id).all()


@router.put("/ingredients/{ingredient_id}", response_model=IngredientOut)
def update_ingredient(
    ingredient_id: int,
    req: IngredientCreate,
    current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
    db: Session = Depends(get_db),
):
    ing = db.query(Ingredient).filter(
        Ingredient.id == ingredient_id,
        Ingredient.organization_id == current_user.organization_id,
    ).first()
    if not ing:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    for k, v in req.model_dump().items():
        setattr(ing, k, v)
    db.commit()
    db.refresh(ing)
    return ing
