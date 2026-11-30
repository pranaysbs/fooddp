"""
POS connections.

Square: working connector (OAuth, read-only, incremental sync into item_sales).
Toast / Clover: listed as unavailable until FoodSavo has partner API credentials;
no connection can be created for them, so nothing is shown as "connected" falsely.

  GET    /pos-integrations/providers
  GET    /pos-integrations/square/authorize?location_id=   → URL to send the browser to
  GET    /pos-integrations/square/callback                  ← Square redirects here
  GET    /pos-integrations/                                 connections for the org
  GET    /pos-integrations/{id}/square-locations
  PUT    /pos-integrations/{id}                             choose the Square location
  POST   /pos-integrations/{id}/sync                        incremental sync
  GET    /pos-integrations/{id}/logs                        sync history
  DELETE /pos-integrations/{id}                             disconnect (revokes the token)
"""
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from app.access import get_location_or_404, require_feature
from app.config import settings
from app.database import Base, get_db
from app.integrations import square
from app.middleware import CurrentUser, RoleRequired
from app.models.db_models import AuditLog, ImportJob, ImportJobStatus, ItemSale, ItemSaleHourly, Location, User

router = APIRouter(prefix="/pos-integrations", tags=["pos_integrations"])
logger = logging.getLogger("uvicorn.error")
INITIAL_SYNC_DAYS = 90


class POSConnection(Base):
    __tablename__ = "pos_connections"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False, index=True)
    provider = Column(String, nullable=False)
    api_key = Column(String, nullable=False)          # encrypted access token (Fernet)
    api_secret = Column(String)                       # unused (legacy)
    merchant_id = Column(String)
    pos_location_id = Column(String, nullable=False)  # provider's location id ("" until chosen)
    is_active = Column(Boolean, default=True)
    status = Column(String, default="connected")      # connected | needs_location | error | legacy_unverified
    last_error = Column(Text)
    last_sync = Column(DateTime(timezone=True))
    synced_through = Column(DateTime(timezone=True))
    token_expires_at = Column(DateTime(timezone=True))
    refresh_token_enc = Column(Text)
    environment = Column(String, default="production")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# ---------------------------------------------------------------------------
# Token encryption
# ---------------------------------------------------------------------------

def _fernet():
    from cryptography.fernet import Fernet
    if not settings.POS_ENCRYPTION_KEY:
        raise HTTPException(status_code=503, detail="POS connections aren't configured on this server.")
    return Fernet(settings.POS_ENCRYPTION_KEY.encode())


def encrypt(v: Optional[str]) -> Optional[str]:
    return None if v is None else _fernet().encrypt(v.encode()).decode()


def decrypt(v: Optional[str]) -> Optional[str]:
    from cryptography.fernet import InvalidToken
    if not v:
        return None
    try:
        return _fernet().decrypt(v.encode()).decode()
    except InvalidToken:
        return None   # legacy plaintext or rotated key: treat as unusable


def _client(conn: POSConnection, transport=None) -> square.SquareClient:
    return square.SquareClient(decrypt(conn.api_key), transport=transport)


def _aware(dt):
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Providers & OAuth
# ---------------------------------------------------------------------------

@router.get("/providers")
def providers(current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    from app.markets import org_market
    if org_market(db, current_user.organization_id) == "IN":
        # Square, Toast and Clover are US-market POS systems; Indian restaurants import their billing report instead
        return [{"provider": "file_import", "name": "Your billing / POS software", "status": "unavailable",
                 "detail": "Export an item-sales report (CSV or Excel) from your billing software and import it. "
                           "Direct POS sync is not available in India yet."}]
    return [
        {"provider": "square", "name": "Square",
         "status": "available" if square.is_configured() else "not_configured",
         "environment": settings.SQUARE_ENVIRONMENT,
         "detail": None if square.is_configured() else "Square credentials haven't been set up on this server yet.",
         "data": "Completed orders → units sold per item, daypart and day (read-only)."},
        {"provider": "toast", "name": "Toast", "status": "unavailable",
         "detail": "Toast API access requires Toast partner approval. Import a Toast Product Mix report instead."},
        {"provider": "clover", "name": "Clover", "status": "unavailable",
         "detail": "Clover requires an approved Clover App Market listing. Import a Clover item sales report instead."},
    ]


@router.get("/square/authorize")
def square_authorize(location_id: int, current_user: User = Depends(RoleRequired("owner", "admin")),
                     _plan: User = Depends(require_feature("pos_integration")), db: Session = Depends(get_db)):
    from app.markets import org_market
    if org_market(db, current_user.organization_id) == "IN":
        raise HTTPException(status_code=400, detail="Square is not available in India. Import an item-sales report instead.")
    if not square.is_configured():
        raise HTTPException(status_code=503, detail="Square isn't configured on this server yet.")
    get_location_or_404(db, current_user, location_id)
    state = jwt.encode({"org": current_user.organization_id, "uid": current_user.id, "loc": location_id,
                        "nonce": secrets.token_urlsafe(8), "purpose": "square_oauth",
                        "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp())},
                       settings.JWT_SECRET, algorithm="HS256")
    return {"authorize_url": square.authorize_url(state)}


def _app_redirect(**params) -> RedirectResponse:
    from urllib.parse import urlencode
    return RedirectResponse(f"{settings.APP_BASE_URL}/integrations?{urlencode(params)}", status_code=302)


@router.get("/square/callback")
def square_callback(code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None,
                    db: Session = Depends(get_db)):
    if error or not code or not state:
        return _app_redirect(error="square_denied")
    try:
        st = jwt.decode(state, settings.JWT_SECRET, algorithms=["HS256"])
        assert st.get("purpose") == "square_oauth"
    except Exception:
        return _app_redirect(error="square_state")
    loc = db.query(Location).filter(Location.id == st["loc"], Location.organization_id == st["org"]).first()
    if not loc:
        return _app_redirect(error="square_location")
    try:
        client = square.SquareClient()
        tok = client.exchange_code(code)
        client.token = tok["access_token"]
        sq_locations = [l for l in client.locations() if l.get("status", "ACTIVE") == "ACTIVE"]
    except square.SquareError as exc:
        logger.warning("[POS] Square OAuth failed for org %s: %s", st["org"], exc)
        return _app_redirect(error="square_exchange")

    conn = db.query(POSConnection).filter(POSConnection.organization_id == st["org"], POSConnection.location_id == loc.id,
                                          POSConnection.provider == "square").first()
    if not conn:
        conn = POSConnection(organization_id=st["org"], location_id=loc.id, provider="square", pos_location_id="")
        db.add(conn)
    conn.api_key = encrypt(tok["access_token"])
    conn.refresh_token_enc = encrypt(tok.get("refresh_token"))
    conn.token_expires_at = square.parse_expiry(tok.get("expires_at"))
    conn.merchant_id = tok.get("merchant_id")
    conn.environment = settings.SQUARE_ENVIRONMENT
    conn.is_active = True
    conn.last_error = None
    if len(sq_locations) == 1:
        conn.pos_location_id = sq_locations[0]["id"]
        conn.status = "connected"
    else:
        conn.status = "needs_location"
    db.add(AuditLog(organization_id=st["org"], user_id=st["uid"], action="pos_connect", entity_type="POSConnection"))
    db.commit()
    return _app_redirect(connected="square", connection=conn.id)


# ---------------------------------------------------------------------------
# Connection management
# ---------------------------------------------------------------------------

def _out(c: POSConnection) -> dict:
    return {"id": c.id, "provider": c.provider, "location_id": c.location_id, "status": c.status,
            "pos_location_id": c.pos_location_id or None, "merchant_id": c.merchant_id,
            "environment": c.environment, "last_sync": c.last_sync, "synced_through": c.synced_through,
            "last_error": c.last_error, "is_active": c.is_active, "created_at": c.created_at,
            "next_scheduled_sync": None}


def _get_conn(db, user, connection_id) -> POSConnection:
    c = db.query(POSConnection).filter(POSConnection.id == connection_id,
                                       POSConnection.organization_id == user.organization_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Connection not found")
    get_location_or_404(db, user, c.location_id)
    return c


@router.get("/")
def list_connections(current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    from app.access import accessible_location_ids
    q = db.query(POSConnection).filter(POSConnection.organization_id == current_user.organization_id)
    allowed = accessible_location_ids(db, current_user)
    if allowed is not None:
        q = q.filter(POSConnection.location_id.in_(allowed))
    rows = q.all()
    for c in rows:
        # Connections made with the old pasted-API-key form were never verified
        if c.provider != "square" or decrypt(c.api_key) is None:
            c.status = "legacy_unverified"
    return [_out(c) for c in rows]


@router.get("/{connection_id}/square-locations")
def square_locations(connection_id: int, current_user: User = Depends(RoleRequired("owner", "admin")),
                     db: Session = Depends(get_db)):
    c = _get_conn(db, current_user, connection_id)
    try:
        return [{"id": l["id"], "name": l.get("name"), "timezone": l.get("timezone"), "status": l.get("status")}
                for l in _client(c).locations()]
    except square.SquareError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class ChooseLocation(BaseModel):
    pos_location_id: str


@router.put("/{connection_id}")
def choose_location(connection_id: int, req: ChooseLocation,
                    current_user: User = Depends(RoleRequired("owner", "admin")), db: Session = Depends(get_db)):
    c = _get_conn(db, current_user, connection_id)
    try:
        valid = {l["id"] for l in _client(c).locations()}
    except square.SquareError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    if req.pos_location_id not in valid:
        raise HTTPException(status_code=400, detail="That Square location isn't on this account")
    c.pos_location_id = req.pos_location_id
    c.status = "connected"
    db.commit()
    return _out(c)


def run_square_sync(db: Session, c: POSConnection, user_id: Optional[int], transport=None,
                    now: Optional[datetime] = None) -> dict:
    """Incremental sync. Whole local days in the window are replaced, so re-syncing never duplicates."""
    from zoneinfo import ZoneInfo
    loc = db.query(Location).filter(Location.id == c.location_id).first()
    tz = ZoneInfo(loc.timezone or "America/New_York")
    now = now or datetime.now(timezone.utc)
    client = _client(c, transport)
    if not client.token:
        raise HTTPException(status_code=409, detail="This connection's credentials can't be read. Reconnect Square.")

    # Refresh the access token when it's within a day of expiring
    if c.token_expires_at and _aware(c.token_expires_at) < now + timedelta(days=1) and c.refresh_token_enc:
        tok = client.refresh(decrypt(c.refresh_token_enc))
        c.api_key = encrypt(tok["access_token"])
        c.refresh_token_enc = encrypt(tok.get("refresh_token")) or c.refresh_token_enc
        c.token_expires_at = square.parse_expiry(tok.get("expires_at"))
        client.token = tok["access_token"]

    since = _aware(c.synced_through) - timedelta(days=1) if c.synced_through else now - timedelta(days=INITIAL_SYNC_DAYS)
    start_local = since.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    job = ImportJob(organization_id=c.organization_id, location_id=c.location_id, source="pos_square",
                    status=ImportJobStatus.PROCESSING, started_at=now, created_by_user_id=user_id,
                    original_filename=f"Square {start_local.date()} → {now.astimezone(tz).date()}")
    db.add(job)
    db.flush()
    hourly: dict = {}
    try:
        agg, orders_seen, skipped = square.aggregate_orders(
            client.completed_orders(c.pos_location_id, start_local.astimezone(timezone.utc), now), loc.timezone,
            hourly=hourly)
    except square.SquareError as exc:
        job.status, job.completed_at, job.error_log = ImportJobStatus.FAILED, now, json.dumps([str(exc)])
        c.status, c.last_error = "error", str(exc)
        db.commit()
        raise HTTPException(status_code=502, detail=f"Square sync failed: {exc}")

    db.query(ItemSale).filter(ItemSale.organization_id == c.organization_id, ItemSale.location_id == c.location_id,
                              ItemSale.source == "pos_square", ItemSale.sale_date >= start_local.date()) \
        .delete(synchronize_session=False)
    for (d, daypart, name), v in agg.items():
        db.add(ItemSale(organization_id=c.organization_id, location_id=c.location_id, sale_date=d, daypart=daypart,
                        menu_item_name=name, quantity=round(v["quantity"], 3), revenue=round(v["revenue"], 2),
                        source="pos_square", import_job_id=job.id))
    # Order hour per item, kept for stockout detection (same replace-the-window rule as item_sales)
    db.query(ItemSaleHourly).filter(ItemSaleHourly.organization_id == c.organization_id,
                                    ItemSaleHourly.location_id == c.location_id,
                                    ItemSaleHourly.source == "pos_square",
                                    ItemSaleHourly.sale_date >= start_local.date()) \
        .delete(synchronize_session=False)
    for (d, hour, name), q in hourly.items():
        db.add(ItemSaleHourly(organization_id=c.organization_id, location_id=c.location_id, sale_date=d,
                              hour=hour, menu_item_name=name, quantity=round(q, 3), source="pos_square"))
    job.rows_total, job.rows_imported, job.rows_skipped = orders_seen, len(agg), skipped
    job.status, job.completed_at = ImportJobStatus.COMPLETED, now
    if skipped:
        job.error_log = json.dumps([f"{skipped} line item(s) without an item name (custom amounts) were not counted."])
    c.last_sync, c.synced_through, c.status, c.last_error = now, now, "connected", None
    db.commit()
    return {"import_job_id": job.id, "orders": orders_seen, "item_day_rows": len(agg),
            "skipped_line_items": skipped, "from": start_local.date().isoformat()}


@router.post("/{connection_id}/sync")
def sync(connection_id: int, current_user: User = Depends(RoleRequired("owner", "admin", "manager")),
         _plan: User = Depends(require_feature("pos_integration")), db: Session = Depends(get_db)):
    c = _get_conn(db, current_user, connection_id)
    if c.provider != "square":
        raise HTTPException(status_code=409, detail="This connection was created before verified POS support. Disconnect it.")
    if not c.pos_location_id:
        raise HTTPException(status_code=409, detail="Choose which Square location to sync first.")
    return run_square_sync(db, c, current_user.id)


@router.get("/{connection_id}/logs")
def logs(connection_id: int, current_user: User = Depends(CurrentUser()), db: Session = Depends(get_db)):
    c = _get_conn(db, current_user, connection_id)
    rows = db.query(ImportJob).filter(ImportJob.organization_id == c.organization_id,
                                      ImportJob.location_id == c.location_id,
                                      ImportJob.source == f"pos_{c.provider}").order_by(ImportJob.created_at.desc()).limit(50)
    return [{"id": j.id, "status": j.status.value, "started_at": j.started_at, "completed_at": j.completed_at,
             "orders": j.rows_total, "rows_imported": j.rows_imported, "skipped": j.rows_skipped,
             "window": j.original_filename, "errors": json.loads(j.error_log) if j.error_log else []} for j in rows]


@router.delete("/{connection_id}")
def disconnect(connection_id: int, current_user: User = Depends(RoleRequired("owner", "admin")),
               db: Session = Depends(get_db)):
    c = _get_conn(db, current_user, connection_id)
    if c.provider == "square" and decrypt(c.api_key) and square.is_configured():
        try:
            _client(c).revoke()
        except Exception as exc:
            logger.warning("[POS] Square revoke failed (continuing): %s", type(exc).__name__)
    db.delete(c)
    db.add(AuditLog(organization_id=current_user.organization_id, user_id=current_user.id, action="pos_disconnect",
                    entity_type="POSConnection", entity_id=connection_id))
    db.commit()
    return {"message": "Disconnected. Previously imported sales are kept."}
