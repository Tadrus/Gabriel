"""Quota tests: windows, limits, rollover, reserve/settle/release, API shape.

Behavior pinned by the backend contract (section 7 & 17) and plan section 11.5.2.
"""
from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.calendar_rules import TZ
from app.db import SessionLocal
from app.errors import ApiError
from app.models import Payment, Subscription, UsageEvent
from app.pricing import llm_cost_usd, plan_weekly_usd, q6
from app.quota import (
    prev_week_bounds,
    quota_state,
    release,
    reserve,
    settle,
    week_bounds,
)
from app.quota import QuotaState
from tests.helpers import auth_cookies, create_anon, create_session_token, create_user

NOW = datetime(2026, 12, 22, 3, 0, 0, tzinfo=UTC)  # a Tuesday, in UTC


def _add_subscription(db, user, *, tier="basic", status="active", period_start=None,
                      period_end=None):
    pay = Payment(user_id=user.id, kind="subscription", tier=tier, amount_idr=25000,
                  fee_direction="BUYER", status="paid", locale="id",
                  paid_at=NOW, provider_ref=f"ref-sub-{user.id}")
    db.add(pay)
    db.flush()
    sub = Subscription(
        user_id=user.id, payment_id=pay.id, tier=tier, status=status,
        period_start=period_start or (NOW - timedelta(days=30)),
        period_end=period_end or (NOW + timedelta(days=30)),
    )
    db.add(sub)
    db.commit()
    return sub


# ---------------------------------------------------------------------------
# windows
# ---------------------------------------------------------------------------
def test_week_bounds_are_monday_wib_midnight():
    start, end = week_bounds(NOW)
    assert end - start == timedelta(days=7)
    assert start.astimezone(TZ).weekday() == 0  # Monday
    assert start.astimezone(TZ).hour == 0
    assert start.astimezone(TZ).minute == 0


def test_daily_limit_is_half_of_weekly(db):
    user = create_user(db)
    state = quota_state(db, user_id=user.id, now=NOW)
    assert state.plan == "free"
    expected = q6(state.limit_usd * Decimal("0.5"))
    assert state.daily_limit_usd == expected


# ---------------------------------------------------------------------------
# rollover (subscribers only)
# ---------------------------------------------------------------------------
def test_rollover_only_for_subscriber_basic_cap(db):
    user = create_user(db)
    _add_subscription(db, user, tier="basic")
    state = quota_state(db, user_id=user.id, now=NOW)
    base = plan_weekly_usd("basic")
    assert state.plan == "basic"
    assert state.rollover_usd == base  # prev week unused -> full base rollover
    assert state.limit_usd == 2 * base  # capped at 2x base
    assert state.subscription_active is True


def test_rollover_none_for_free_user(db):
    user = create_user(db)
    state = quota_state(db, user_id=user.id, now=NOW)
    assert state.plan == "free"
    assert state.rollover_usd == Decimal(0)
    assert state.limit_usd == plan_weekly_usd("free")


def test_rollover_none_for_expired_subscription(db):
    user = create_user(db)
    _add_subscription(db, user, tier="basic", status="expired",
                      period_end=NOW - timedelta(days=1))
    state = quota_state(db, user_id=user.id, now=NOW)
    assert state.plan == "free"
    assert state.rollover_usd == Decimal(0)


def test_rollover_uses_prev_week_usage(db):
    user = create_user(db)
    _add_subscription(db, user, tier="basic")
    pw_start, pw_end = prev_week_bounds(NOW)
    base = plan_weekly_usd("basic")
    used_prev = q6(base * Decimal("0.25"))
    db.add(UsageEvent(user_id=user.id, model="m", kind="chat", cost_usd=used_prev,
                      status="settled", created_at=pw_start + timedelta(hours=1)))
    db.commit()
    state = quota_state(db, user_id=user.id, now=NOW)
    assert state.rollover_usd == base - used_prev
    assert state.limit_usd == base + (base - used_prev)


# ---------------------------------------------------------------------------
# remaining_pct rounding / clamp
# ---------------------------------------------------------------------------
def test_remaining_pct_rounding_and_clamp():
    assert QuotaState._remaining_pct(Decimal("100"), Decimal("0")) == 100
    assert QuotaState._remaining_pct(Decimal("100"), Decimal("100")) == 0
    assert QuotaState._remaining_pct(Decimal("100"), Decimal("34")) == 66
    assert QuotaState._remaining_pct(Decimal("100"), Decimal("50.4")) == 50  # round-half-up
    assert QuotaState._remaining_pct(Decimal("0"), Decimal("0")) == 0  # zero limit


# ---------------------------------------------------------------------------
# reserve blocking windows
# ---------------------------------------------------------------------------
def test_reserve_blocks_daily_when_daily_is_blocker(db):
    user = create_user(db)
    base = plan_weekly_usd("free")
    daily_limit = q6(base * Decimal("0.5"))
    db.add(UsageEvent(user_id=user.id, model="m", kind="chat", cost_usd=daily_limit,
                      status="settled"))
    db.commit()
    with pytest.raises(ApiError) as ei:
        reserve(db, user_id=user.id, model="m", kind="chat",
                estimate_usd=q6(Decimal("0.000001")), now=NOW)
    assert ei.value.code == "quota_exhausted"
    assert ei.value.extra["window"] == "daily"


def test_reserve_blocks_weekly_when_both_blocked(db):
    user = create_user(db)
    base = plan_weekly_usd("free")
    daily_limit = q6(base * Decimal("0.5"))
    db.add(UsageEvent(user_id=user.id, model="m", kind="chat", cost_usd=daily_limit,
                      status="settled"))
    db.commit()
    with pytest.raises(ApiError) as ei:
        reserve(db, user_id=user.id, model="m", kind="chat",
                estimate_usd=q6(base * Decimal("0.6")), now=NOW)
    assert ei.value.code == "quota_exhausted"
    assert ei.value.extra["window"] == "weekly"


# ---------------------------------------------------------------------------
# settle / release
# ---------------------------------------------------------------------------
def test_settle_updates_cost(db):
    user = create_user(db)
    ev_id = reserve(db, user_id=user.id, model="m", kind="chat",
                    estimate_usd=q6(Decimal("0.0001")), now=NOW)
    settle(db, ev_id, input_tokens=10, cached_tokens=2, output_tokens=3,
           cost_usd=Decimal("0.0005"))
    row = db.get(UsageEvent, ev_id)
    assert row.status == "settled"
    assert row.cost_usd == Decimal("0.000500")
    assert row.input_tokens == 10


def test_release_deletes_row(db):
    user = create_user(db)
    ev_id = reserve(db, user_id=user.id, model="m", kind="chat",
                    estimate_usd=q6(Decimal("0.0001")), now=NOW)
    release(db, ev_id)
    assert db.get(UsageEvent, ev_id) is None


# ---------------------------------------------------------------------------
# pricing: cached tokens at 0.015
# ---------------------------------------------------------------------------
def test_cached_tokens_priced_at_0_015():
    # uncached 200 @ 0.06 + cached 800 @ 0.015 + out 100 @ 0.18 = 42/1e6
    assert llm_cost_usd("text", 1000, 800, 100) == Decimal("0.000042")


# ---------------------------------------------------------------------------
# parallel reserve: exactly one of two concurrent reserves succeeds
# ---------------------------------------------------------------------------
def test_parallel_reserve_only_one_succeeds(db):
    user = create_user(db)
    base = plan_weekly_usd("free")
    est = q6(base * Decimal("0.4"))  # fits daily (0.5x) once, not after that
    results: list[tuple] = []
    barrier = threading.Barrier(2)

    def worker():
        sess = SessionLocal()
        try:
            barrier.wait(timeout=10)
            reserve(sess, user_id=user.id, model="m", kind="chat",
                    estimate_usd=est, now=NOW)
            results.append(("ok",))
        except ApiError as exc:
            results.append((exc.code, exc.extra.get("window")))
        finally:
            sess.close()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)
    assert not t1.is_alive() and not t2.is_alive()

    oks = [r for r in results if r[0] == "ok"]
    blocks = [r for r in results if r[0] != "ok"]
    assert len(oks) == 1
    assert len(blocks) == 1
    assert blocks[0][0] == "quota_exhausted"


# ---------------------------------------------------------------------------
# GET /api/quota shape (user, anon, none)
# ---------------------------------------------------------------------------
def test_quota_api_user_shape(client, db):
    user = create_user(db)
    token = create_session_token(db, user)
    resp = client.get("/api/quota", cookies=auth_cookies(token))
    assert resp.status_code == 200
    j = resp.json()
    assert j["plan"] == "free"
    assert set(j["daily"]) == {"remaining_pct", "reset_at"}
    assert set(j["weekly"]) == {
        "remaining_pct", "reset_at", "rollover_usd", "base_limit_usd",
        "limit_usd", "used_usd",
    }
    assert j["subscription"] == {"active": False, "tier": None, "period_end": None}
    assert j["weekly"]["used_usd"] == 0.0
    assert j["weekly"]["limit_usd"] == j["weekly"]["base_limit_usd"]


def test_quota_api_anon_shape(client, db):
    _anon, raw = create_anon(db)
    resp = client.get("/api/quota", cookies={"gabriel_anon": raw})
    assert resp.status_code == 200
    j = resp.json()
    assert j["plan"] == "anon"
    assert "daily" in j and "weekly" in j and "subscription" in j
    assert j["subscription"]["active"] is False


def test_quota_api_requires_principal(client):
    resp = client.get("/api/quota")
    assert resp.status_code == 401
    assert resp.json()["code"] == "login_required"