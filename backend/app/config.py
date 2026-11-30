from pydantic_settings import BaseSettings
from typing import List
import os

# Resolve DB path relative to this file so it always points to
# backend/food_predictor.db regardless of which directory uvicorn is
# started from.
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_DB_URL = f"sqlite:///{os.path.join(_BACKEND_DIR, 'food_predictor.db')}"


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = _DEFAULT_DB_URL

    # ML Model
    MODEL_PATH: str = "ml_model.pkl"

    # App
    APP_NAME: str = "FoodSavo"
    ENVIRONMENT: str = "development"

    # JWT — set JWT_SECRET as an env var in production, must be stable across restarts
    JWT_SECRET: str = "dev-secret-key-change-in-production-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 24

    # CORS — comma-separated, no spaces. Production frontend included by default.
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,https://foodsavo.com,https://www.foodsavo.com"

    # Azure — set these in App Service → Configuration → App settings
    AZURE_WEBAPP_NAME: str = ""          # e.g. foodsavo-api
    WEBSITE_HOSTNAME: str = ""           # injected automatically by Azure App Service

    # Trial
    TRIAL_DAYS: int = 14

    # Razorpay (payment gateway — for future billing integration)
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""

    # Neon Object Storage (S3-compatible)
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_ENDPOINT_URL_S3: str = ""
    AWS_REGION: str = "us-east-2"
    NEON_STORAGE_BUCKET: str = "assets"

    # Neon Realtime
    NEON_REALTIME_URL: str = ""
    NEON_REALTIME_SECRET: str = ""

    # Sessions
    ACCESS_TOKEN_MINUTES: int = 60
    REFRESH_TOKEN_DAYS: int = 30

    # Public URL of the web app (used in emails and OAuth redirects)
    APP_BASE_URL: str = "https://foodsavo.com"
    API_BASE_URL: str = "https://api.foodsavo.com"

    # Email (any SMTP relay: SendGrid, Azure Communication Services, SES…). Empty = email disabled.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "FoodSavo <support@foodsavo.com>"   # must be a verified sender at the SMTP provider

    # PayPal with manual confirmation. Set at least one; both empty = pilot mode (nothing to pay).
    PAYPAL_ME_HANDLE: str = ""       # e.g. "foodsavo" → https://paypal.me/foodsavo/297USD
    PAYPAL_EMAIL: str = ""           # shown to customers who pay from the PayPal app/site instead
    # India: customers pay by UPI to this ID and enter the UTR; FoodSavo staff confirm by hand (same flow as PayPal)
    UPI_VPA: str = ""                # e.g. "foodsavo@okhdfcbank". Empty = Indian accounts stay on the free trial.
    UPI_PAYEE_NAME: str = "FoodSavo"
    BILLING_GRACE_DAYS: int = 7      # days after a paid period ends before features lock
    PAYMENT_REQUEST_TTL_DAYS: int = 14  # unpaid payment requests expire after this

    # POS connectors. Tokens are encrypted with this Fernet key (generate with
    # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
    POS_ENCRYPTION_KEY: str = ""
    SQUARE_APPLICATION_ID: str = ""
    SQUARE_APPLICATION_SECRET: str = ""
    SQUARE_ENVIRONMENT: str = "sandbox"   # sandbox | production

    # FoodSavo staff allowed to see platform-wide metrics (comma-separated emails)
    PLATFORM_ADMIN_EMAILS: str = ""

    # Uploads
    MAX_UPLOAD_MB: int = 10
    MAX_UPLOAD_ROWS: int = 100_000

    class Config:
        env_file = ".env"
        extra = "ignore"  # Silently ignore any unrecognised env vars

    @property
    def platform_admin_emails(self) -> set:
        return {e.strip().lower() for e in self.PLATFORM_ADMIN_EMAILS.split(",") if e.strip()}

    @property
    def allowed_origins_list(self) -> List[str]:
        origins = []
        for o in self.ALLOWED_ORIGINS.split(","):
            o = o.strip().rstrip("/")
            if not o:
                continue
            # Normalize: prepend https:// if the user forgot the scheme
            if not o.startswith(("http://", "https://")):
                o = "https://" + o
            origins.append(o)
        # Always guarantee the production frontends are allowed, even if the
        # env var was set incorrectly on the hosting dashboard.
        for guaranteed in ("https://foodsavo.com", "https://www.foodsavo.com"):
            if guaranteed not in origins:
                origins.append(guaranteed)
        return origins


settings = Settings()

DEFAULT_JWT_SECRET = "dev-secret-key-change-in-production-min-32-chars"
if settings.ENVIRONMENT == "production" and (
    settings.JWT_SECRET == DEFAULT_JWT_SECRET or len(settings.JWT_SECRET) < 32
):
    # The default secret is public (it's in this file): anyone could forge a login for any user.
    raise RuntimeError(
        "JWT_SECRET must be set to a random value of at least 32 characters in production. "
        "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
    )
