from contextlib import asynccontextmanager
import logging
import os
import re
import traceback
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

import app.models.db_models
from app.database import engine, Base
from app.config import settings
from app.migrations import run_migrations
from app.routers import (
    predictions, meals, feedback, dashboard, auth, organizations, 
    menu, inventory, leads, subscriptions, quick_entry, analytics,
    pos_integrations, payments, imports, waste, importer, purchasing, roi,
    forecast, prep, billing, stock, hq, privacy, starter_packs, demand_overrides,
)

logger = logging.getLogger("uvicorn.error")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run migrations safely during startup without blocking process initialization."""
    try:
        run_migrations()
    except Exception as e:
        logger.error(f"[Startup] Migration error: {e}", exc_info=True)
    yield

# Rate limiter (keyed by client IP)
limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])

app = FastAPI(title=settings.APP_NAME, version="2.0.0", lifespan=lifespan)

# Rate limiting middleware
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# CORS: only FoodSavo domains, origins listed in ALLOWED_ORIGINS, and localhost outside
# production. Third-party preview hosts (*.vercel.app, *.azurestaticapps.net, …) are NOT
# trusted by default: anyone can create a site there. Add specific preview URLs to
# ALLOWED_ORIGINS when you need them.
_allowed = [o.rstrip("/").lower() for o in settings.allowed_origins_list if o != "*"]
_FOODSAVO_RE = re.compile(r"^https://([a-z0-9-]+\.)*foodsavo\.com$")
_LOCAL_RE = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?$")


def is_origin_allowed(origin: str) -> bool:
    if not origin:
        return False
    norm = origin.rstrip("/").lower()
    if norm in _allowed or _FOODSAVO_RE.match(norm):
        return True
    return settings.ENVIRONMENT != "production" and bool(_LOCAL_RE.match(norm))


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed,
    allow_origin_regex=r"^https://([a-zA-Z0-9-]+\.)*foodsavo\.com$"
    + ("" if settings.ENVIRONMENT == "production" else r"|^http://(localhost|127\.0\.0\.1)(:\d+)?$"),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Origin", "X-Requested-With"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def ensure_cors_headers(request: Request, call_next):
    """Fallback: guarantee CORS headers on every response, including errors,
    500 exceptions, and preflights that might bypass standard middleware."""
    origin = request.headers.get("origin", "")
    allowed = is_origin_allowed(origin)

    # Directly respond to OPTIONS preflights with full CORS allowlist
    if request.method == "OPTIONS":
        response = JSONResponse(content="OK", status_code=200)
        if origin and allowed:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
            req_headers = request.headers.get("access-control-request-headers", "Authorization, Content-Type")
            response.headers["Access-Control-Allow-Headers"] = req_headers
            response.headers["Access-Control-Max-Age"] = "86400"
        return response

    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error(
            f"Unhandled exception in request {request.method} {request.url.path}: {exc}\n{traceback.format_exc()}"
        )
        response = JSONResponse(
            status_code=500,
            content={"detail": "Something went wrong on our side. Please try again."},
        )

    if origin and allowed:
        existing = {k.lower() for k in response.headers.keys()}
        if "access-control-allow-origin" not in existing:
            response.headers["Access-Control-Allow-Origin"] = origin
        if "access-control-allow-methods" not in existing:
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        if "access-control-allow-headers" not in existing:
            response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, Accept, Origin, X-Requested-With"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch any unhandled exception and guarantee CORS headers so browsers don't mask 500 errors."""
    logger.error(f"Global exception caught on {request.method} {request.url.path}: {exc}\n{traceback.format_exc()}")
    origin = request.headers.get("origin", "")
    headers = {}
    if origin and is_origin_allowed(origin):
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, Accept, Origin, X-Requested-With"
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on our side. Please try again."},
        headers=headers,
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add HTTP security headers to every response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    # Only set HSTS in production (https)
    if settings.ENVIRONMENT == "production":
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
    return response


# Include routers (order matters for route specificity)
app.include_router(auth.router)
app.include_router(organizations.router)
app.include_router(menu.router)
app.include_router(inventory.router)
app.include_router(leads.router)
app.include_router(subscriptions.router)
app.include_router(pos_integrations.router)
app.include_router(quick_entry.router)
app.include_router(analytics.router)
app.include_router(predictions.router)
app.include_router(meals.router)
app.include_router(feedback.router)
app.include_router(dashboard.router)
app.include_router(payments.router)
app.include_router(imports.router)
app.include_router(waste.router)
app.include_router(importer.router)
app.include_router(purchasing.router)
app.include_router(roi.router)
app.include_router(forecast.router)
app.include_router(prep.router)
app.include_router(billing.router)
app.include_router(stock.router)
app.include_router(hq.router)
app.include_router(privacy.router)
app.include_router(starter_packs.router)
app.include_router(demand_overrides.router)


@app.api_route("/", methods=["GET", "HEAD"])
def root():
    return {
        "message": f"{settings.APP_NAME} API",
        "version": "2.0.0",
        "docs": "/docs",
        "environment": settings.ENVIRONMENT
    }


@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    return {
        "status": "ok",
        "environment": settings.ENVIRONMENT,
        "app": settings.APP_NAME,
        # Short commit SHA baked into the image at build time (the deploy workflow checks it)
        "build": os.getenv("GIT_SHA", "dev"),
    }


@app.api_route("/healthz", methods=["GET", "HEAD"])
def healthz():
    return {
        "status": "ok",
        "environment": settings.ENVIRONMENT,
        "app": settings.APP_NAME
    }
