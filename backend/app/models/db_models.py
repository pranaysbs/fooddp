from sqlalchemy import Column, Integer, String, Float, Date, DateTime, Boolean, Enum as SQLEnum, ForeignKey, Text, BigInteger
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
from enum import Enum as PyEnum
from datetime import datetime


class UserRole(str, PyEnum):
    """User roles for RBAC."""
    OWNER = "owner"
    ADMIN = "admin"
    MANAGER = "manager"
    KITCHEN_STAFF = "kitchen_staff"
    ANALYST = "analyst"
    VIEW_ONLY = "view_only"


class SubscriptionStatus(str, PyEnum):
    """Subscription states."""
    TRIAL = "trial"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class LeadStatus(str, PyEnum):
    """Lead status in sales funnel."""
    NEW = "new"
    CONTACTED = "contacted"
    DEMO_SCHEDULED = "demo_scheduled"
    PILOT = "pilot"
    TRIAL = "trial"
    CONVERTED = "converted"
    LOST = "lost"


# ============================================================================
# MULTI-TENANT CORE
# ============================================================================

class Organization(Base):
    """Represents a customer business/kitchen."""
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    # US business types: independent_restaurant, restaurant_group, franchise_operator,
    # franchise_hq, cafe_chain, qsr, fast_casual, other
    business_type = Column(String)
    business_type_detail = Column(String)   # human-readable label
    phone = Column(String)
    email = Column(String)
    address = Column(String)
    city = Column(String)
    state = Column(String, default="")     # 2-letter US state code
    zip_code = Column(String)
    country = Column(String, default="US")
    website = Column(String)
    logo_url = Column(String)
    # Number of locations the owner stated at signup (informational)
    stated_location_count = Column(Integer, default=1)
    # If set, operational records older than this are purged by app.privacy.apply_retention
    data_retention_days = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    users = relationship("User", back_populates="organization", cascade="all, delete-orphan")
    locations = relationship("Location", back_populates="organization", cascade="all, delete-orphan")
    subscriptions = relationship("Subscription", back_populates="organization", cascade="all, delete-orphan")
    menus = relationship("Menu", back_populates="organization", cascade="all, delete-orphan")
    ingredients = relationship("Ingredient", back_populates="organization", cascade="all, delete-orphan")
    meal_logs = relationship("MealLog", back_populates="organization", cascade="all, delete-orphan")
    predictions = relationship("Prediction", back_populates="organization", cascade="all, delete-orphan")
    waste_records = relationship("WasteRecord", back_populates="organization", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="organization", cascade="all, delete-orphan")
    leads = relationship("Lead", back_populates="organization", cascade="all, delete-orphan")


class User(Base):
    """User account with role-based access."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    full_name = Column(String)
    role = Column(SQLEnum(UserRole), default=UserRole.MANAGER)
    is_active = Column(Boolean, default=True)
    email_verified = Column(Boolean, default=False)
    # Incremented to revoke every outstanding token (password change, "log out everywhere")
    token_version = Column(Integer, default=0)
    last_login = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="users")
    audit_logs = relationship("AuditLog", back_populates="user", cascade="all, delete-orphan")


class Location(Base):
    """Physical kitchen/location within an organization."""
    __tablename__ = "locations"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    address = Column(String)
    city = Column(String)
    state = Column(String)             # 2-letter US state code, e.g. "CA"
    zip_code = Column(String)
    phone = Column(String)
    # Timezone: IANA string, e.g. "America/Chicago"
    timezone = Column(String, default="America/New_York")
    latitude = Column(Float)
    longitude = Column(Float)
    avg_daily_meals = Column(Integer)  # Expected average meals per day
    # JSON list of weekday integers [0-6] where 0=Mon, 6=Sun
    operating_days = Column(String)
    # JSON object: {"monday": "07:00-22:00", "tuesday": "07:00-22:00", ...}
    operating_hours = Column(Text)
    meal_periods = Column(String)      # breakfast,lunch,dinner
    is_active = Column(Boolean, default=True)
    region_id = Column(Integer, ForeignKey("regions.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    region = relationship("Region", back_populates="locations", foreign_keys=[region_id])
    organization = relationship("Organization", back_populates="locations")
    meal_logs = relationship("MealLog", back_populates="location", cascade="all, delete-orphan")
    inventory = relationship("Inventory", back_populates="location", cascade="all, delete-orphan")


# ============================================================================
# BILLING & SUBSCRIPTIONS
# ============================================================================

class SubscriptionPlan(Base):
    """Available subscription tiers."""
    __tablename__ = "subscription_plans"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)  # Core, Intelligence, Command
    description = Column(String)
    monthly_price = Column(Float)  # In USD
    annual_price = Column(Float)  # In USD (total annual cost)
    max_locations = Column(Integer, default=1)
    max_users = Column(Integer, default=5)
    features = Column(Text)  # JSON string of features
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    subscriptions = relationship("Subscription", back_populates="plan")


class Subscription(Base):
    """Customer subscription & billing."""
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    plan_id = Column(Integer, ForeignKey("subscription_plans.id"))
    status = Column(SQLEnum(SubscriptionStatus), default=SubscriptionStatus.TRIAL)
    trial_end_date = Column(DateTime(timezone=True))
    billing_date = Column(DateTime(timezone=True))
    next_billing_date = Column(DateTime(timezone=True))
    cancelled_at = Column(DateTime(timezone=True))
    # Billing (set only when FoodSavo staff confirm a PayPal payment; stripe_* columns are unused legacy)
    plan_code = Column(String)                 # starter | growth | enterprise (legacy: core/intelligence/command)
    billing_interval = Column(String)          # month | year
    quantity = Column(Integer, default=1)      # billed locations
    stripe_customer_id = Column(String, index=True)
    stripe_subscription_id = Column(String, index=True)
    current_period_end = Column(DateTime(timezone=True))
    cancel_at_period_end = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="subscriptions")
    plan = relationship("SubscriptionPlan", back_populates="subscriptions")


# ============================================================================
# MENU & RECIPES
# ============================================================================

class Menu(Base):
    """Menu for a location."""
    __tablename__ = "menus"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    name = Column(String)  # e.g., "Standard Menu", "Special Menu"
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="menus")
    items = relationship("MenuItem", back_populates="menu", cascade="all, delete-orphan")


class MenuItem(Base):
    """Dish in a menu."""
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True)
    menu_id = Column(Integer, ForeignKey("menus.id"), nullable=False, index=True)
    dish_name = Column(String, nullable=False)
    category = Column(String)  # main, side, dessert, etc.
    serving_size = Column(Float)  # ounces or fluid ounces (US)
    selling_price = Column(Float)  # In USD
    cost_per_serving = Column(Float)  # In USD
    expected_servings = Column(Integer)  # For a typical day
    waste_percentage = Column(Float, default=5.0)  # Expected waste %
    # Items that substitute for each other (e.g. "burgers"): a promo on one pulls demand from the others
    substitution_group = Column(String, nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    menu = relationship("Menu", back_populates="items")
    recipes = relationship("Recipe", back_populates="menu_item", cascade="all, delete-orphan")


class Recipe(Base):
    """Ingredients for a menu item."""
    __tablename__ = "recipes"

    id = Column(Integer, primary_key=True, index=True)
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=False, index=True)
    ingredient_name = Column(String, nullable=False)
    # Link to the org's ingredient record (preferred over matching by name)
    ingredient_id = Column(Integer, ForeignKey("ingredients.id"), nullable=True, index=True)
    quantity = Column(Float)  # Amount needed per serving (US units)
    unit = Column(String)  # lbs, oz, gal, fl oz, pcs, etc.
    # Usable share after trimming/cooking (e.g. 85 = 85% of purchased weight is usable)
    yield_pct = Column(Float, default=100.0)
    # Extra allowance for prep loss, on top of the yield adjustment
    waste_allowance_pct = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    menu_item = relationship("MenuItem", back_populates="recipes")


# ============================================================================
# INVENTORY
# ============================================================================

class Ingredient(Base):
    """Available ingredients for an organization."""
    __tablename__ = "ingredients"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    unit = Column(String)  # lbs, oz, gal, fl oz, pcs, etc. (US units)
    unit_cost = Column(Float)  # Cost per unit (USD)
    supplier = Column(String)
    sku = Column(String)
    # Purchasing constraints (expressed in the ingredient's own unit)
    pack_size = Column(Float)          # e.g. 40 (a 40 lb case)
    min_order_qty = Column(Float)      # minimum quantity per order
    lead_time_days = Column(Integer)   # supplier lead time
    shelf_life_days = Column(Integer)
    storage = Column(String)           # dry | refrigerated | frozen
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="ingredients")
    inventory = relationship("Inventory", back_populates="ingredient", cascade="all, delete-orphan")


class Inventory(Base):
    """Current stock of ingredients at a location."""
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    ingredient_id = Column(Integer, ForeignKey("ingredients.id"), nullable=False, index=True)
    current_stock = Column(Float)  # Current quantity
    reorder_level = Column(Float)  # Low stock threshold
    avg_daily_usage = Column(Float)  # Average consumption per day
    safety_stock = Column(Float)     # Optional override; otherwise days-of-usage rule applies
    last_updated = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    organization = relationship("Organization")
    location = relationship("Location", back_populates="inventory")
    ingredient = relationship("Ingredient", back_populates="inventory")


# ============================================================================
# DEMAND TRACKING (ENHANCED)
# ============================================================================

class MealLog(Base):
    """Historical meal data with tenant isolation."""
    __tablename__ = "meal_logs"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    date = Column(Date, nullable=False)
    meal_type = Column(String, nullable=False)          # breakfast / lunch / dinner
    day_of_week = Column(Integer)                       # 0=Mon … 6=Sun
    is_holiday = Column(Boolean, default=False)
    has_event = Column(Boolean, default=False)
    event_type = Column(String)  # wedding, corporate, festival, etc.
    weather = Column(String, default="clear")           # clear | cloudy | rainy
    temperature = Column(Float)  # Celsius
    menu_item = Column(String)
    predicted_count = Column(Integer)
    actual_count = Column(Integer)
    # US food-prep categories (all tracked in lbs)
    main_prepared_lbs = Column(Float)    # Main / entree prepared
    side_prepared_lbs = Column(Float)    # Sides / vegetables prepared
    starch_prepared_lbs = Column(Float)  # Bread / starches prepared
    main_wasted_lbs = Column(Float, default=0)
    side_wasted_lbs = Column(Float, default=0)
    starch_wasted_lbs = Column(Float, default=0)
    total_waste_lbs = Column(Float, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="meal_logs")
    location = relationship("Location", back_populates="meal_logs")


class Prediction(Base):
    """Demand predictions with tenant isolation."""
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    prediction_date = Column(Date, nullable=False)
    meal_type = Column(String, nullable=False)
    predicted_count = Column(Integer)
    # US food-prep recommendations (all in lbs)
    main_lbs = Column(Float)    # Main / entree
    side_lbs = Column(Float)    # Sides / vegetables
    starch_lbs = Column(Float)  # Bread / starches  ← was missing
    confidence_score = Column(Float)
    model_source = Column(String, default="synthetic")  # "synthetic" | "real"
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="predictions")


class WasteRecord(Base):
    """Detailed waste tracking — standalone entries, not tied to meal logs."""
    __tablename__ = "waste_records"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    # Optional link to meal log if waste comes from over-prep
    meal_log_id = Column(Integer, ForeignKey("meal_logs.id"), nullable=True, index=True)
    # What was wasted
    item_name = Column(String)       # Menu item or ingredient name
    item_type = Column(String, default="ingredient")  # "menu_item" | "ingredient"
    waste_lbs = Column(Float)
    waste_percentage = Column(Float)
    waste_cost = Column(Float)       # USD
    # Why it was wasted
    reason = Column(String)  # overproduction, spoilage, expiration, prep_error, customer_return, storage, other
    notes = Column(Text)
    waste_date = Column(Date)
    recorded_by_user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="waste_records")


# ============================================================================
# FEEDBACK & MODEL IMPROVEMENT
# ============================================================================

class Feedback(Base):
    """Feedback for improving predictions — tenant-isolated."""
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    meal_log_id = Column(Integer, ForeignKey("meal_logs.id"))
    actual_count = Column(Integer)
    predicted_count = Column(Integer)
    prepared_quantity = Column(Float)
    remaining_quantity = Column(Float)
    waste_quantity = Column(Float)
    reason = Column(String)  # rain, holiday, event_cancelled, low_footfall, other
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ============================================================================
# PAYMENTS
# ============================================================================

class Payment(Base):
    """Record of a completed payment (gateway-agnostic)."""
    __tablename__ = "payments"

    id              = Column(Integer, primary_key=True, index=True)
    user_id         = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    # Gateway fields (PayPal; legacy Razorpay rows)
    gateway         = Column(String, default="paypal")       # "paypal" | legacy "razorpay"
    order_id        = Column(String, unique=True, nullable=False)   # Gateway order/session ID
    payment_id      = Column(String, unique=True, nullable=True)    # Gateway payment/charge ID
    plan_id         = Column(String, nullable=False)                # "core" | "intelligence" | "command"
    billing_cycle   = Column(String, default="monthly")            # "monthly" | "annual"
    amount_cents    = Column(Integer, default=0)                    # Amount in USD cents
    currency        = Column(String, default="USD")
    status          = Column(String, default="completed")
    created_at      = Column(DateTime(timezone=True), server_default=func.now())


# ============================================================================
# LEADS & CRM
# ============================================================================

class Lead(Base):
    """Lead in sales pipeline."""
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"))  # Nullable initially
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    phone = Column(String)
    business_name = Column(String)
    business_type = Column(String)  # restaurant, hotel, cafeteria, etc.
    location_count = Column(Integer)
    avg_daily_meals = Column(Integer)
    status = Column(SQLEnum(LeadStatus), default=LeadStatus.NEW)
    source = Column(String)  # website, demo, referral, etc.
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="leads")


# ============================================================================
# AUDIT LOG
# ============================================================================

class AuditLog(Base):
    """Track all important actions for compliance."""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String, nullable=False)  # login, logout, create_prediction, etc.
    entity_type = Column(String)  # User, MealLog, Prediction, etc.
    entity_id = Column(Integer)
    changes = Column(Text)  # JSON string of before/after
    ip_address = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="audit_logs")
    user = relationship("User", back_populates="audit_logs")


# ============================================================================
# AUTH TOKENS (password reset, email verification)
# ============================================================================

class PasswordResetToken(Base):
    """Single-use password reset tokens (expires in 1 hour)."""
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token = Column(String, unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")


class EmailVerificationToken(Base):
    """Email verification tokens (expires in 24 hours)."""
    __tablename__ = "email_verification_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token = Column(String, unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    verified_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")


# ============================================================================
# IMPORT / SYNC JOBS
# ============================================================================

class ImportJobStatus(str, PyEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class ImportJob(Base):
    """Tracks CSV uploads and POS sync operations."""
    __tablename__ = "import_jobs"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=True, index=True)
    # Source: "csv_sales" | "csv_inventory" | "csv_menu" | "pos_toast" | "pos_square" | "pos_clover"
    source = Column(String, nullable=False)
    original_filename = Column(String)
    storage_key = Column(String)   # Key in Neon Object Storage
    status = Column(SQLEnum(ImportJobStatus), default=ImportJobStatus.PENDING)
    rows_total = Column(Integer, default=0)
    rows_imported = Column(Integer, default=0)
    rows_skipped = Column(Integer, default=0)
    rows_failed = Column(Integer, default=0)
    error_log = Column(Text)  # JSON array of error messages (capped at 50)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    created_by_user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    organization = relationship("Organization")


# ============================================================================
# REGION (Franchise hierarchy: Org → Region → Location)
# ============================================================================

class Region(Base):
    """Geographic or operational grouping within a franchise."""
    __tablename__ = "regions"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    description = Column(String)
    manager_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    organization = relationship("Organization")
    locations = relationship("Location", back_populates="region", foreign_keys="[Location.region_id]")


# ============================================================================
# ITEM-LEVEL SALES, FORECASTS AND PREP
# Grain: Location × Date × Daypart × Menu item
# ============================================================================

class ItemSale(Base):
    """Quantity of one menu item sold at a location on a date (and optional daypart)."""
    __tablename__ = "item_sales"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    sale_date = Column(Date, nullable=False, index=True)
    daypart = Column(String, default="all_day")      # breakfast | lunch | dinner | late_night | all_day
    menu_item_name = Column(String, nullable=False, index=True)
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=True)
    quantity = Column(Float, nullable=False)
    revenue = Column(Float)                           # USD
    on_promotion = Column(Boolean, default=False)
    source = Column(String, default="manual")         # manual | csv | pos_toast | pos_square | pos_clover
    import_job_id = Column(Integer, ForeignKey("import_jobs.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ForecastRun(Base):
    """One training + backtest run. Acts as the model version record."""
    __tablename__ = "forecast_runs"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    version = Column(Integer, nullable=False)          # increments per location
    method_selected = Column(String)                   # seasonal_naive | xgboost | cold_start
    history_days = Column(Integer)
    items_count = Column(Integer)
    training_rows = Column(Integer)
    # Backtest metrics (JSON): {"seasonal_naive": {...}, "xgboost": {...}, "by_item": {...}}
    metrics = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ItemForecast(Base):
    """Stored forecast for one item/date, kept for forecast-vs-actual comparison."""
    __tablename__ = "item_forecasts"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    forecast_run_id = Column(Integer, ForeignKey("forecast_runs.id"), nullable=False, index=True)
    forecast_date = Column(Date, nullable=False, index=True)
    menu_item_name = Column(String, nullable=False)
    predicted_qty = Column(Float, nullable=False)
    lower_qty = Column(Float)     # 10th percentile of backtest error distribution
    upper_qty = Column(Float)     # 90th percentile
    method = Column(String)
    data_sufficiency = Column(String)   # sufficient | limited | insufficient
    explanation = Column(Text)          # JSON: comparison, drivers, action
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PrepTask(Base):
    """A line on the daily kitchen prep checklist."""
    __tablename__ = "prep_tasks"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    prep_date = Column(Date, nullable=False, index=True)
    menu_item_name = Column(String, nullable=False)
    planned_qty = Column(Float, nullable=False)       # servings
    forecast_qty = Column(Float)
    actual_prepared_qty = Column(Float)
    status = Column(String, default="pending")        # pending | done | skipped
    shortage_qty = Column(Float)                      # ran out — servings short
    excess_qty = Column(Float)                        # left over — servings unused
    notes = Column(Text)
    completed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ============================================================================
# SESSIONS, ACCESS, STOCK, ROI
# ============================================================================

class RefreshToken(Base):
    """Rotating refresh token. Only a SHA-256 hash is stored."""
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String, unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserLocationAccess(Base):
    """Locations a manager/staff user may work with. Owners and admins see every location."""
    __tablename__ = "user_location_access"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class StockMovement(Base):
    """Every change to stock: deliveries, counts, usage, waste, adjustments."""
    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    ingredient_id = Column(Integer, ForeignKey("ingredients.id"), nullable=False, index=True)
    movement_type = Column(String, nullable=False)   # purchase | count | usage | waste | adjustment
    quantity = Column(Float, nullable=False)          # signed change (count = new absolute level)
    unit_cost = Column(Float)                         # USD per ingredient unit (purchases)
    total_cost = Column(Float)                        # USD (purchases)
    supplier = Column(String)
    invoice_ref = Column(String)
    expires_on = Column(Date)
    movement_date = Column(Date, nullable=False)
    note = Column(Text)
    created_by_user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class RoiBaseline(Base):
    """Reference period the customer chose before (or at the start of) using FoodSavo."""
    __tablename__ = "roi_baselines"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=True, index=True)  # null = whole org
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    # Optional manual figure, e.g. from the customer's own pre-FoodSavo waste log
    manual_waste_cost_usd = Column(Float)
    manual_sales_usd = Column(Float)
    notes = Column(Text)
    created_by_user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PaymentRequest(Base):
    """
    A PayPal payment the customer intends to make, confirmed by FoodSavo staff by hand.
    awaiting_payment → submitted (customer gave a PayPal transaction ID) → confirmed | rejected
    awaiting_payment → cancelled | expired
    """
    __tablename__ = "payment_requests"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reference = Column(String, unique=True, nullable=False, index=True)   # customer puts this in the PayPal note
    plan_code = Column(String, nullable=False)
    billing_interval = Column(String, nullable=False)                      # month | year
    quantity = Column(Integer, nullable=False)                             # locations billed
    amount_cents = Column(Integer, nullable=False)                         # computed server-side
    currency = Column(String, default="USD")
    method = Column(String, default="paypal")                              # paypal (US) | upi (India)
    status = Column(String, default="awaiting_payment", index=True)
    # The customer's payment reference: PayPal transaction ID, or the 12-digit UPI UTR. (Column name is historical.)
    paypal_transaction_id = Column(String, index=True)
    payer_email = Column(String)
    customer_note = Column(Text)
    submitted_at = Column(DateTime(timezone=True))
    reviewed_at = Column(DateTime(timezone=True))
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"))
    review_note = Column(Text)
    period_start = Column(DateTime(timezone=True))   # set on confirmation
    period_end = Column(DateTime(timezone=True))
    expires_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ============================================================================
# DEMAND OVERRIDES (promos, viral spikes, local events) AND INTRADAY NOWCASTS
# ============================================================================

class OverrideType(str, PyEnum):
    PROMO = "PROMO"
    VIRAL_SPIKE = "VIRAL_SPIKE"
    LOCAL_EVENT = "LOCAL_EVENT"


class DemandOverride(Base):
    """
    A manager-entered lift on top of the model forecast for one menu item.
    Applied after the model at read time: per-daypart quantity × multiplier, then + additive_units.
    location_id NULL = applies to every location in the organization (org-wide promo).
    daypart NULL = the whole day.
    """
    __tablename__ = "demand_overrides"
    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=True, index=True)
    menu_item_id = Column(Integer, ForeignKey("menu_items.id", ondelete="SET NULL"), nullable=True)
    # Forecasts and sales are keyed by item name, so the name is stored too (and used for matching)
    menu_item_name = Column(String, nullable=False, index=True)
    daypart = Column(String, nullable=True)            # breakfast | lunch | dinner | late_night | all_day | NULL
    start_date = Column(Date, nullable=False, index=True)
    end_date = Column(Date, nullable=False, index=True)
    override_type = Column(SQLEnum(OverrideType, native_enum=False, length=20), nullable=False)
    multiplier = Column(Float, nullable=False, default=1.0)
    additive_units = Column(Integer, nullable=False, default=0)
    label = Column(String)                             # short name shown in explanation tags, e.g. "BOGO Promo"
    # PROMO only: price discount, 0-0.9. Feeds the model's own-promo and substitution-group cannibalization features
    discount_pct = Column(Float, nullable=True)
    notes = Column(Text)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    deactivated_at = Column(DateTime(timezone=True))
    deactivated_by = Column(Integer, ForeignKey("users.id"), nullable=True)


class IntradayVelocityAlert(Base):
    """
    Logged when today's sales so far for an item run at >= 1.5x the expected run-rate for the time of day.
    nowcast_qty is the scaled full-day quantity that replaces the forecast for alert_date.
    """
    __tablename__ = "intraday_velocity_alerts"
    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    alert_date = Column(Date, nullable=False, index=True)
    menu_item_name = Column(String, nullable=False)
    daypart = Column(String)                           # daypart in progress at as_of
    as_of = Column(DateTime(timezone=True), nullable=False)
    sold_so_far = Column(Float, nullable=False)
    expected_so_far = Column(Float, nullable=False)
    velocity_ratio = Column(Float, nullable=False)     # sold_so_far / expected_so_far
    applied_factor = Column(Float, nullable=False)     # factor used for the rest of the current daypart
    baseline_qty = Column(Float, nullable=False)       # full-day forecast before the nowcast (after overrides)
    nowcast_qty = Column(Float, nullable=False)        # sold so far + scaled remaining demand
    source = Column(String)                            # item_sales | request
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ============================================================================
# DEMAND CLEANING: hourly POS sales and stockout imputations
# ============================================================================

class ItemSaleHourly(Base):
    """Units of one item sold in one local clock hour. Recorded from POS syncs (Square) going forward."""
    __tablename__ = "item_sales_hourly"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    sale_date = Column(Date, nullable=False, index=True)
    hour = Column(Integer, nullable=False)              # 0-23, location local time
    menu_item_name = Column(String, nullable=False, index=True)
    quantity = Column(Float, nullable=False)
    source = Column(String, default="pos_square")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class DemandImputation(Base):
    """
    Demand that a stockout hid: sold_qty is what the POS recorded, imputed_qty is the estimated true demand used
    for training. Rebuilt on every forecast run for the location.
    """
    __tablename__ = "demand_imputations"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    sale_date = Column(Date, nullable=False, index=True)
    daypart = Column(String, nullable=False)
    menu_item_name = Column(String, nullable=False)
    sold_qty = Column(Float, nullable=False)
    imputed_qty = Column(Float, nullable=False)
    reason = Column(String, nullable=False)             # ingredient_stockout | zero_sale_anomaly | hourly_sellout
    detail = Column(Text)
    was_imputed = Column(Boolean, nullable=False, default=True)
    forecast_run_id = Column(Integer, ForeignKey("forecast_runs.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
