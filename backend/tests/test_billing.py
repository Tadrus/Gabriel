"""Billing & public-funds tests (backend contract section 17)."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.billing import routes as billing_routes
from app.errors import ApiError
from app.main import create_app
from app.models import FundAllocation, Payment, Subscription, UsageEvent
from tests.fakes import make_services
from tests.helpers import auth_cookies, create_session_token, create_user


@pytest.fixture()
def bc(db):
    """A client whose services carry an iPaymu VA so callbacks can be signed."""
    services = make_services(ipaymu_va="VATEST123", ipaymu_api_key="ipaymu-key")
    return TestClient(create_app(worker=False, services=services))


@pytest.fixture(autouse=True)
def _clear_donate_rate():
    billing_routes._donate_hits.clear()
    yield
    billing_routes._donate_hits.clear()


def _sign(client, payload) -> tuple[bytes, dict]:
    va = client.app.state.services.settings.ipaymu_va
    raw = json.dumps(payload).encode("utf-8")
    sig = hmac.new(va.encode(), raw, hashlib.sha256).hexdigest()
    return raw, {"signature": sig, "Content-Type": "application/json"}


def _post_callback(client, payload):
    raw, headers = _sign(client, payload)
    return client.post("/api/billing/ipaymu/callback", content=raw, headers=headers)


def _checkout(client, token, tier):
    return client.post(
        "/api/billing/checkout",
        json={"kind": "subscription", "tier": tier},
        cookies=auth_cookies(token),
    )


# ---------------------------------------------------------------------------
# checkout
# ---------------------------------------------------------------------------
def test_checkout_amounts_and_fee_direction(bc, db):
    user = create_user(db, email="sub@example.com")
    token = create_session_token(db, user)

    for tier, amount in (("basic", 25000), ("plus", 49000)):
        resp = _checkout(bc, token, tier)
        assert resp.status_code == 200
        body = resp.json()
        assert body["pay_url"].startswith("https://pay.test/")
        pay = db.get(Payment, UUID(body["payment_id"]))
        assert pay is not None
        assert pay.kind == "subscription"
        assert pay.tier == tier
        assert pay.amount_idr == amount
        assert pay.fee_direction == "BUYER"
        assert pay.status == "pending"
        assert pay.user_id == user.id
        assert pay.provider_ref is not None
        assert pay.provider_payload is not None


def test_checkout_requires_login(client):
    resp = client.post(
        "/api/billing/checkout", json={"kind": "subscription", "tier": "basic"}
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "login_required"


# ---------------------------------------------------------------------------
# donate
# ---------------------------------------------------------------------------
def test_donate_validation(bc, db):
    base = {"donor_email": "donor@example.com"}
    too_big = bc.post("/api/billing/donate", json={"amount_idr": 5_000_001, **base})
    assert too_big.status_code == 422
    assert too_big.json()["code"] == "amount_too_large"

    too_small = bc.post("/api/billing/donate", json={"amount_idr": 999, **base})
    assert too_small.status_code == 422
    assert too_small.json()["code"] == "invalid_request"

    bad_email = bc.post(
        "/api/billing/donate", json={"amount_idr": 1000, "donor_email": "nope"}
    )
    assert bad_email.status_code == 422
    assert bad_email.json()["code"] == "invalid_request"


def test_donate_valid(bc, db):
    resp = bc.post(
        "/api/billing/donate",
        json={"amount_idr": 100000, "donor_email": "  Donor@Example.COM ",
              "donor_message": "Jazakallahu khairan"},
        cookies={"gabriel_lang": "en"},
    )
    assert resp.status_code == 200
    body = resp.json()
    pay = db.get(Payment, UUID(body["payment_id"]))
    assert pay.kind == "donation"
    assert pay.amount_idr == 100000
    assert pay.fee_direction == "MERCHANT"
    assert pay.donor_email == "donor@example.com"
    assert pay.donor_message == "Jazakallahu khairan"
    assert pay.locale == "en"  # from gabriel_lang cookie
    assert pay.user_id is None


def test_donate_locale_defaults_to_id(bc, db):
    resp = bc.post(
        "/api/billing/donate",
        json={"amount_idr": 2000, "donor_email": "d@example.com"},
    )
    assert resp.status_code == 200
    pay = db.get(Payment, UUID(resp.json()["payment_id"]))
    assert pay.locale == "id"


def test_donate_rate_limit(bc, db):
    body = {"amount_idr": 1000, "donor_email": "rate@example.com"}
    for _ in range(10):
        assert bc.post("/api/billing/donate", json=body).status_code == 200
    resp = bc.post("/api/billing/donate", json=body)
    assert resp.status_code == 429
    assert resp.json()["code"] == "rate_limited"
    assert "reset_at" in resp.json()


# ---------------------------------------------------------------------------
# ipaymu callback
# ---------------------------------------------------------------------------
def test_callback_bad_signature(bc, db):
    resp = bc.post(
        "/api/billing/ipaymu/callback",
        content=b'{"status":"berhasil"}',
        headers={"signature": "wrong"},
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "invalid_request"


def test_callback_paid_creates_subscription_and_idempotent(bc, db):
    user = create_user(db, email="sub@example.com")
    token = create_session_token(db, user)
    pay = db.get(Payment, UUID(_checkout(bc, token, "basic").json()["payment_id"]))

    payload = {
        "reference_id": pay.provider_ref, "status": "berhasil",
        "trx_id": "TRX1", "fee": 500,
    }
    resp = _post_callback(bc, payload)
    assert resp.status_code == 200

    db.refresh(pay)
    assert pay.status == "paid"
    assert pay.fee_idr == 500
    assert pay.paid_at is not None
    assert pay.provider_ref == "TRX1"
    assert pay.provider_payload["status"] == "berhasil"

    sub = db.get(Subscription, user.id)
    assert sub is not None
    assert sub.status == "active"
    assert sub.tier == "basic"
    assert sub.payment_id == pay.id
    assert sub.period_end - sub.period_start == timedelta(days=30)

    # Repeat the identical callback -> no double effects.
    resp2 = _post_callback(bc, payload)
    assert resp2.status_code == 200
    assert db.scalar(select(func.count()).select_from(Subscription)) == 1


def test_callback_upgrade_keeps_period_start(bc, db):
    user = create_user(db, email="sub@example.com")
    token = create_session_token(db, user)

    pay1 = db.get(Payment, UUID(_checkout(bc, token, "basic").json()["payment_id"]))
    _post_callback(bc, {"reference_id": pay1.provider_ref, "status": "berhasil",
                        "trx_id": "TRX1"})
    sub = db.get(Subscription, user.id)
    ps1, pe1 = sub.period_start, sub.period_end

    pay2 = db.get(Payment, UUID(_checkout(bc, token, "plus").json()["payment_id"]))
    _post_callback(bc, {"reference_id": pay2.provider_ref, "status": "berhasil",
                        "trx_id": "TRX2"})

    db.refresh(sub)
    assert sub.tier == "plus"
    assert sub.status == "active"
    assert sub.period_start == ps1  # upgrade keeps period_start
    assert sub.period_end == pe1 + timedelta(days=30)


def test_donation_callback_thanks_once_no_quota_change(bc, db):
    pid = bc.post(
        "/api/billing/donate",
        json={"amount_idr": 50000, "donor_email": "donor@example.com"},
    ).json()["payment_id"]
    pay = db.get(Payment, UUID(pid))
    mailer = bc.app.state.services.mailer

    _post_callback(bc, {"reference_id": pay.provider_ref, "status": "berhasil",
                        "trx_id": "DTX1"})
    db.refresh(pay)
    assert pay.status == "paid"
    assert len(mailer.sent) == 1
    assert mailer.sent[0]["to"] == "donor@example.com"
    assert "donor@example.com" in mailer.sent[0]["body"]

    # Repeat -> exactly one email, no extra effects.
    _post_callback(bc, {"reference_id": pay.provider_ref, "status": "berhasil",
                        "trx_id": "DTX1"})
    assert len(mailer.sent) == 1
    assert db.scalar(select(func.count()).select_from(Subscription)) == 0
    assert db.scalar(select(func.count()).select_from(UsageEvent)) == 0


def test_callback_unknown_reference_is_noop(bc, db):
    resp = _post_callback(bc, {"reference_id": "does-not-exist", "status": "berhasil"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


# ---------------------------------------------------------------------------
# history / pledge
# ---------------------------------------------------------------------------
def test_history_shape(client, db):
    user = create_user(db, email="alice@example.com")
    token = create_session_token(db, user)
    db.add(Payment(user_id=user.id, kind="subscription", tier="basic",
                   amount_idr=25000, fee_direction="BUYER", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-sub"))
    db.add(Payment(user_id=None, kind="donation", donor_email="alice@example.com",
                   amount_idr=50000, fee_direction="MERCHANT", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-alice"))
    db.add(Payment(user_id=None, kind="donation", donor_email="bob@example.com",
                   amount_idr=10000, fee_direction="MERCHANT", status="pending", locale="id"))
    db.commit()

    resp = client.get("/api/billing/history", cookies=auth_cookies(token))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 2  # bob's donation excluded
    assert {r["kind"] for r in rows} == {"subscription", "donation"}
    required = {"id", "kind", "tier", "amount_idr", "fee_idr", "status",
                "paid_at", "created_at"}
    assert required <= set(rows[0])


def test_history_requires_login(client):
    assert client.get("/api/billing/history").status_code == 401


def test_pledge(client):
    resp = client.get("/api/billing/pledge")
    assert resp.status_code == 200
    assert "Perjanjian Penggunaan Penghasilan" in resp.json()["text"]


# ---------------------------------------------------------------------------
# public funds
# ---------------------------------------------------------------------------
def test_public_funds(client, db):
    db.add(Payment(user_id=None, kind="donation", donor_email="a@x.com",
                   amount_idr=100000, fee_direction="MERCHANT", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-a"))
    db.add(Payment(user_id=None, kind="donation", donor_email="b@x.com",
                   amount_idr=50000, fee_direction="MERCHANT", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-b"))
    db.add(Payment(user_id=None, kind="donation", donor_email="c@x.com",
                   amount_idr=9999, fee_direction="MERCHANT", status="pending", locale="id"))
    db.add(FundAllocation(category="pengembangan_operasional", amount_idr=30000,
                          note="ops", occurred_on=date(2026, 12, 1)))
    db.add(FundAllocation(category="sedekah", amount_idr=20000, note="charity",
                          occurred_on=date(2026, 12, 1)))
    db.commit()

    resp = client.get("/api/public/funds")
    assert resp.status_code == 200
    j = resp.json()
    assert j["collected_idr"] == 150000
    assert j["spent_dev_ops_idr"] == 30000
    assert j["donated_idr"] == 20000
    assert j["unspent_idr"] == 100000


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def test_cli_allocate_rejects_future_and_over(services, db):
    from app.cli import main

    db.add(Payment(user_id=None, kind="donation", donor_email="a@x.com",
                   amount_idr=10000, fee_direction="MERCHANT", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-cli"))
    db.commit()

    # future date
    rc = main(["funds", "allocate", "--category", "sedekah", "--amount", "1000",
               "--note", "n", "--date", "2027-01-01"], services=services)
    assert rc == 2

    # over-allocation (collected 10000, already 0 allocated)
    rc = main(["funds", "allocate", "--category", "sedekah", "--amount", "10001",
               "--note", "n", "--date", "2026-12-01"], services=services)
    assert rc == 2
    assert db.scalar(select(func.count()).select_from(FundAllocation)) == 0

    # valid allocation
    rc = main(["funds", "allocate", "--category", "pengembangan_operasional",
               "--amount", "4000", "--note", "hosting", "--date", "2026-12-01"],
              services=services)
    assert rc == 0
    row = db.scalar(select(FundAllocation))
    assert row.amount_idr == 4000
    assert row.category == "pengembangan_operasional"


def test_cli_donor_report_one_email_per_donor(services, mailer, db):
    from app.cli import main

    db.add(Payment(user_id=None, kind="donation", donor_email="a@x.com",
                   amount_idr=10000, fee_direction="MERCHANT", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-a1"))
    db.add(Payment(user_id=None, kind="donation", donor_email="a@x.com",
                   amount_idr=20000, fee_direction="MERCHANT", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-a2"))
    db.add(Payment(user_id=None, kind="donation", donor_email="b@y.com",
                   amount_idr=5000, fee_direction="MERCHANT", status="paid", locale="id",
                   paid_at=datetime.now(UTC), provider_ref="ref-b1"))
    db.commit()

    assert main(["donor-report"], services=services) == 0
    assert len(mailer.sent) == 2
    recipients = {m["to"] for m in mailer.sent}
    assert recipients == {"a@x.com", "b@y.com"}
    # no donor's email appears in another donor's message
    by = {m["to"]: m for m in mailer.sent}
    assert "b@y.com" not in by["a@x.com"]["body"]
    assert "a@x.com" not in by["b@y.com"]["body"]


def test_cli_allowlist_prints_15(capsys, services, on):
    from app.cli import main

    for n in range(1, 16):
        on.sources[f"source:{n:02d}"] = {
            "title": f"{n:02d} Kitab {n}", "content": "", "embedded": False,
            "notebook_id": None,
        }
    assert main(["allowlist"], services=services) == 0
    out = capsys.readouterr().out.strip()
    assert out.startswith("PESAN_ALLOWLIST=")
    entries = out[len("PESAN_ALLOWLIST="):].split(",")
    assert len(entries) == 15
    assert all("=" in e for e in entries)


# ---------------------------------------------------------------------------
# iPaymu client
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("va,key", [("", "k"), ("v", "")])
def test_ipaymu_create_payment_requires_va_or_key(va, key):
    from app.billing.ipaymu import IpaymuClient
    from app.config import Settings

    client = IpaymuClient(Settings(ipaymu_va=va, ipaymu_api_key=key))
    with pytest.raises(ApiError) as ei:
        client.create_payment(
            kind="subscription", tier="basic", amount_idr=25000,
            buyer_name="x", buyer_email="x@y.com", fee_direction="BUYER",
            reference_id="r", notify_url="n", return_url="r",
        )
    assert ei.value.code == "billing_unavailable"
    assert ei.value.status == 503