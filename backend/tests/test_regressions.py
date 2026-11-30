"""Bugs found in production."""
from datetime import datetime, timedelta, timezone

from tests.conftest import register


def test_location_with_null_columns_still_lists(client):
    """A location inserted by SQL with NULL meal_periods/timezone used to make GET /locations return 500."""
    from app.database import SessionLocal
    from app.models.db_models import Location
    org = register(client, "Null Columns Co")
    db = SessionLocal()
    try:
        db.add(Location(organization_id=org["org_id"], name="Inserted by SQL", meal_periods=None,
                        timezone=None, operating_days=None, is_active=None))
        db.commit()
    finally:
        db.close()
    res = client.get(f"/organizations/{org['org_id']}/locations", headers=org["headers"])
    assert res.status_code == 200, res.text
    assert res.json()[0]["name"] == "Inserted by SQL"
    loc_id = res.json()[0]["id"]
    assert client.get(f"/hq/store/{loc_id}", headers=org["headers"]).status_code == 200


def test_subscription_status_with_timezone_aware_trial_end(client, monkeypatch):
    """PostgreSQL returns aware datetimes; subtracting a naive utcnow() used to raise (500)."""
    from app.database import SessionLocal
    from app.models.db_models import Subscription
    org = register(client, "Aware Dates Co")
    aware_end = datetime.now(timezone.utc) + timedelta(days=5, hours=1)

    db = SessionLocal()
    try:
        sub = db.query(Subscription).filter(Subscription.organization_id == org["org_id"]).first()
        sub.trial_end_date = aware_end
        db.commit()
    finally:
        db.close()

    # SQLite drops tzinfo on read; re-attach it so the endpoint sees what PostgreSQL returns
    from sqlalchemy import event
    from app.models.db_models import Subscription as S

    def make_aware(target, context):
        if target.trial_end_date is not None and target.trial_end_date.tzinfo is None:
            target.trial_end_date = target.trial_end_date.replace(tzinfo=timezone.utc)

    event.listen(S, "load", make_aware)
    try:
        res = client.get("/subscriptions/current/status", headers=org["headers"])
    finally:
        event.remove(S, "load", make_aware)
    assert res.status_code == 200, res.text
    assert res.json()["trial_days_remaining"] == 5
