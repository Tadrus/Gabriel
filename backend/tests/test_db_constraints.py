"""Database DDL constraint tests (plan section 4 / contract section 17)."""
from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.calendar_rules import kind_for_date
from app.models import (
    ChatSession,
    Evaluation,
    FundAllocation,
    LoginToken,
    Payment,
    Subscription,
    UsageEvent,
    User,
)
from tests.helpers import create_anon, create_user


def _eval_kind_for(date_: date) -> str:
    return kind_for_date(date_)


def _new_evaluation(db, user, eval_date=None, **kwargs):
    eval_date = eval_date or date(2026, 12, 21)
    return Evaluation(
        user_id=user.id,
        eval_date=eval_date,
        kind=kwargs.get("kind", _eval_kind_for(eval_date)),
        title=kwargs.get("title", "Judul"),
        content=kwargs.get("content", "Isi evaluasi"),
        created_via=kwargs.get("created_via", "page"),
        on_source_id=kwargs.get("on_source_id"),
    )


def _flush_raises(db) -> None:
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


# ---------------------------------------------------------------------------
# users
# ---------------------------------------------------------------------------
def test_user_email_unique(db) -> None:
    create_user(db, email="dup@example.com")
    db.add(User(email="dup@example.com"))
    _flush_raises(db)


def test_user_email_regex(db) -> None:
    db.add(User(email="not-an-email"))
    _flush_raises(db)


# ---------------------------------------------------------------------------
# login_tokens
# ---------------------------------------------------------------------------
def test_one_open_login_token_per_email(db) -> None:
    def _token(email):
        raw = "a" * 64
        return LoginToken(
            email=email,
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )

    db.add(_token("open@example.com"))
    db.commit()
    db.add(_token("open@example.com"))
    _flush_raises(db)


# ---------------------------------------------------------------------------
# evaluations
# ---------------------------------------------------------------------------
def test_evaluations_kind_date_check_rejects_mismatch(db) -> None:
    user = create_user(db)
    # 2026-12-21 is a Monday (harian); mingguan would violate the calendar CHECK.
    db.add(_new_evaluation(db, user, eval_date=date(2026, 12, 21), kind="mingguan"))
    _flush_raises(db)


def test_evaluations_unique_user_date(db) -> None:
    user = create_user(db)
    db.add(_new_evaluation(db, user, eval_date=date(2026, 12, 21)))
    db.commit()
    db.add(_new_evaluation(db, user, eval_date=date(2026, 12, 21)))
    _flush_raises(db)


def test_evaluations_content_too_long_rejected(db) -> None:
    user = create_user(db)
    db.add(_new_evaluation(db, user, content="x" * 60001))
    _flush_raises(db)


def test_evaluations_on_source_id_unique(db) -> None:
    user = create_user(db)
    u2 = create_user(db, email="second@example.com")
    db.add(_new_evaluation(db, user, eval_date=date(2026, 12, 21), on_source_id="source:abc"))
    db.commit()
    db.add(_new_evaluation(db, u2, eval_date=date(2026, 12, 22), on_source_id="source:abc"))
    _flush_raises(db)


# ---------------------------------------------------------------------------
# chat_sessions owner XOR
# ---------------------------------------------------------------------------
def test_chat_sessions_owner_xor_both(db) -> None:
    user = create_user(db)
    anon, _ = create_anon(db)
    db.add(ChatSession(user_id=user.id, anon_id=anon.id))
    _flush_raises(db)


def test_chat_sessions_owner_xor_neither(db) -> None:
    db.add(ChatSession(user_id=None, anon_id=None))
    _flush_raises(db)


# ---------------------------------------------------------------------------
# usage_events owner XOR + cached <= input
# ---------------------------------------------------------------------------
def test_usage_events_owner_xor_both(db) -> None:
    user = create_user(db)
    anon, _ = create_anon(db)
    db.add(
        UsageEvent(user_id=user.id, anon_id=anon.id, model="m", kind="chat", cost_usd=0)
    )
    _flush_raises(db)


def test_usage_events_cached_le_input(db) -> None:
    user = create_user(db)
    db.add(
        UsageEvent(
            user_id=user.id, model="m", kind="chat", cost_usd=0,
            input_tokens=10, cached_tokens=20,
        )
    )
    _flush_raises(db)


# ---------------------------------------------------------------------------
# payments subscription/donation CHECK combos
# ---------------------------------------------------------------------------
def test_payment_donation_with_user_id_rejected(db) -> None:
    user = create_user(db)
    db.add(
        Payment(
            user_id=user.id, kind="donation", amount_idr=1000,
            donor_email="d@example.com", fee_direction="MERCHANT",
        )
    )
    _flush_raises(db)


def test_payment_subscription_wrong_amount_rejected(db) -> None:
    user = create_user(db)
    db.add(
        Payment(
            user_id=user.id, kind="subscription", tier="basic", amount_idr=1000,
            fee_direction="BUYER",
        )
    )
    _flush_raises(db)


def test_payment_donation_missing_email_rejected(db) -> None:
    db.add(
        Payment(
            kind="donation", amount_idr=1000,
            donor_email=None, fee_direction="MERCHANT",
        )
    )
    _flush_raises(db)


def test_subscription_payment_fk_restrict(db) -> None:
    user = create_user(db)
    now = datetime.now(UTC)
    payment = Payment(
        user_id=user.id, kind="subscription", tier="basic", amount_idr=25000,
        fee_direction="BUYER", status="paid", paid_at=now, provider_ref="ref-restrict",
    )
    db.add(payment)
    db.commit()
    sub = Subscription(
        user_id=user.id, payment_id=payment.id, tier="basic",
        period_start=now, period_end=now + timedelta(days=30), status="active",
    )
    db.add(sub)
    db.commit()
    db.delete(payment)
    _flush_raises(db)


# ---------------------------------------------------------------------------
# fund_allocations amount > 0
# ---------------------------------------------------------------------------
def test_fund_allocation_amount_must_be_positive(db) -> None:
    db.add(FundAllocation(category="sedekah", amount_idr=0, note="nol", occurred_on=date(2026, 1, 1)))
    _flush_raises(db)