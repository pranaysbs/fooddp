"""
Square connector (official OAuth 2.0 + Orders API, read-only scopes).

Docs: https://developer.squareup.com/docs/oauth-api/overview
      https://developer.squareup.com/reference/square/orders-api/search-orders
"""
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import httpx

from app.config import settings

SQUARE_VERSION = "2024-07-17"
SCOPES = ["MERCHANT_PROFILE_READ", "ITEMS_READ", "ORDERS_READ"]
MAX_RETRIES = 3


def base_url() -> str:
    return ("https://connect.squareupsandbox.com" if settings.SQUARE_ENVIRONMENT == "sandbox"
            else "https://connect.squareup.com")


def is_configured() -> bool:
    return bool(settings.SQUARE_APPLICATION_ID and settings.SQUARE_APPLICATION_SECRET and settings.POS_ENCRYPTION_KEY)


def authorize_url(state: str) -> str:
    from urllib.parse import urlencode
    q = urlencode({"client_id": settings.SQUARE_APPLICATION_ID, "scope": " ".join(SCOPES),
                   "session": "false", "state": state})
    return f"{base_url()}/oauth2/authorize?{q}"


class SquareError(Exception):
    pass


class SquareClient:
    def __init__(self, access_token: Optional[str] = None, transport: Optional[httpx.BaseTransport] = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.token = access_token
        self.http = httpx.Client(base_url=base_url(), timeout=30, transport=transport)
        self.sleep = sleep

    def _request(self, method: str, path: str, json: Optional[dict] = None, auth: Optional[str] = None) -> dict:
        headers = {"Square-Version": SQUARE_VERSION, "Content-Type": "application/json"}
        headers["Authorization"] = auth or f"Bearer {self.token}"
        for attempt in range(MAX_RETRIES + 1):
            r = self.http.request(method, path, json=json, headers=headers)
            if r.status_code == 429 and attempt < MAX_RETRIES:
                self.sleep(min(float(r.headers.get("Retry-After", 2 ** attempt)), 30))
                continue
            if r.status_code >= 500 and attempt < MAX_RETRIES:
                self.sleep(2 ** attempt)
                continue
            if r.status_code >= 400:
                try:
                    detail = r.json().get("errors", [{}])[0].get("detail") or r.json().get("message")
                except Exception:
                    detail = None
                raise SquareError(f"Square returned {r.status_code}" + (f": {detail}" if detail else ""))
            return r.json()
        raise SquareError("Square rate limit persisted after retries")

    # OAuth --------------------------------------------------------------
    def exchange_code(self, code: str) -> dict:
        return self._request("POST", "/oauth2/token", json={
            "client_id": settings.SQUARE_APPLICATION_ID, "client_secret": settings.SQUARE_APPLICATION_SECRET,
            "code": code, "grant_type": "authorization_code"}, auth="Bearer none")

    def refresh(self, refresh_token: str) -> dict:
        return self._request("POST", "/oauth2/token", json={
            "client_id": settings.SQUARE_APPLICATION_ID, "client_secret": settings.SQUARE_APPLICATION_SECRET,
            "refresh_token": refresh_token, "grant_type": "refresh_token"}, auth="Bearer none")

    def revoke(self) -> None:
        self._request("POST", "/oauth2/revoke", json={"client_id": settings.SQUARE_APPLICATION_ID,
                                                      "access_token": self.token},
                      auth=f"Client {settings.SQUARE_APPLICATION_SECRET}")

    # Data ---------------------------------------------------------------
    def locations(self) -> List[dict]:
        return self._request("GET", "/v2/locations").get("locations", [])

    def completed_orders(self, location_id: str, start: datetime, end: datetime) -> Iterable[dict]:
        cursor = None
        while True:
            body = {
                "location_ids": [location_id], "limit": 500,
                "query": {"filter": {"state_filter": {"states": ["COMPLETED"]},
                                     "date_time_filter": {"closed_at": {"start_at": start.isoformat(),
                                                                        "end_at": end.isoformat()}}},
                          "sort": {"sort_field": "CLOSED_AT", "sort_order": "ASC"}},
            }
            if cursor:
                body["cursor"] = cursor
            data = self._request("POST", "/v2/orders/search", json=body)
            yield from data.get("orders", [])
            cursor = data.get("cursor")
            if not cursor:
                break


def daypart_for_hour(h: int) -> str:
    from app.ml.demand_cleaning import hour_to_daypart   # one definition shared with stockout cleaning
    return hour_to_daypart(h)


def aggregate_orders(orders: Iterable[dict], tz_name: str,
                     hourly: Optional[Dict[tuple, float]] = None) -> Tuple[Dict[tuple, dict], int, int]:
    """
    Sum line items per (local date, daypart, item name).
    Returns (aggregates, orders_seen, line_items_skipped). Custom amounts without an item name are skipped.
    When `hourly` is a dict it is filled with units per (local date, local hour, item name) — used for
    stockout detection (an item that stops selling hours before the kitchen does).
    """
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(tz_name or "America/New_York")
    agg: Dict[tuple, dict] = defaultdict(lambda: {"quantity": 0.0, "revenue": 0.0})
    seen = skipped = 0
    for o in orders:
        seen += 1
        closed = o.get("closed_at") or o.get("created_at")
        if not closed:
            continue
        local = datetime.fromisoformat(closed.replace("Z", "+00:00")).astimezone(tz)
        for li in o.get("line_items", []) or []:
            name = (li.get("name") or "").strip()
            if not name:
                skipped += 1
                continue
            try:
                qty = float(li.get("quantity") or 0)
            except ValueError:
                skipped += 1
                continue
            key = (local.date(), daypart_for_hour(local.hour), name)
            agg[key]["quantity"] += qty
            if hourly is not None:
                hk = (local.date(), local.hour, name)
                hourly[hk] = hourly.get(hk, 0.0) + qty
            agg[key]["revenue"] += (li.get("total_money") or {}).get("amount", 0) / 100.0
    return dict(agg), seen, skipped


def parse_expiry(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
