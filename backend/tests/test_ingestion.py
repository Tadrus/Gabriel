"""ingestion/worker tests: ON call order, embedding, deferral, sweeps (contract §12/17)."""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app import ingestion
from app.models import Evaluation, Job, OnNotebook, UsageEvent
from app.on_client import ONError
from app.quota import quota_state
from tests.helpers import create_user

_CONTENT = "x" * 300  # ~75 tokens -> embed cost 1e-6 USD (non-zero, deferrable)


def _make_user_and_eval(db, email="a@example.com", content=_CONTENT):
    user = create_user(db, email=email)
    ev = Evaluation(
        user_id=user.id, eval_date=date(2026, 12, 22), kind="harian",
        title="Muhasabah", content=content, created_via="page", embed_status="pending",
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return user, ev


def _on_call_order(on) -> list[str]:
    order = []
    for name in ("create_notebook", "create_text_source", "link_source",
                 "source_status", "embed_source"):
        for call in on.calls:
            if call[0] == name:
                order.append(name)
                break
    return order


def test_ingest_full_pipeline_and_embedded(client, db, services, on):
    user, ev = _make_user_and_eval(db)
    ingestion.ingest_evaluation(db, services, ev.id)
    db.refresh(ev)
    assert _on_call_order(on) == [
        "create_notebook", "create_text_source", "link_source", "source_status", "embed_source",
    ]
    assert ev.embed_status == "embedded"
    assert ev.embed_error is None
    assert on.sources[ev.on_source_id]["embedded"] is True
    assert ev.on_source_id.startswith("source:")
    nb = db.get(OnNotebook, user.id)
    assert nb.on_notebook_id.startswith("notebook:")
    # content header carries kind + date for ON chunk context
    content = on.sources[ev.on_source_id]["content"]
    assert content.startswith("EVALUASI HARIAN — 2026-12-22")
    # a settled embed usage event was recorded
    assert db.query(UsageEvent).filter(
        UsageEvent.kind == "embed", UsageEvent.status == "settled"
    ).count() == 1


def test_reindex_deletes_old_source(client, db, services, on):
    _, ev = _make_user_and_eval(db)
    ingestion.ingest_evaluation(db, services, ev.id)
    old_id = ev.on_source_id
    ingestion.ingest_evaluation(db, services, ev.id, reindex=True)
    db.refresh(ev)
    assert ev.on_source_id != old_id
    assert old_id not in on.sources
    assert ev.on_source_id in on.sources
    assert on.sources[ev.on_source_id]["embedded"] is True
    assert old_id in on.embed_calls
    assert ev.on_source_id in on.embed_calls


def test_on_failure_marks_failed_and_retries(client, db, services, on, monkeypatch):
    _, ev = _make_user_and_eval(db, content="isi")
    job_id = ingestion.enqueue(db, "ingest_evaluation", {"evaluation_id": str(ev.id)})

    def failing_embed(source_id):
        on.calls.append(("embed_source", source_id))
        raise ONError("embed boom")

    monkeypatch.setattr(on, "embed_source", failing_embed)
    now = datetime.now(UTC)
    assert ingestion.process_next_job(db, services, now=now) is True
    job = db.get(Job, job_id)
    # first failure -> queued again with 30s backoff, evaluation marked failed
    assert job.status == "queued"
    assert job.run_after > now
    assert job.attempts == 1
    ev = db.get(Evaluation, ev.id)
    assert ev.embed_status == "failed"
    assert "embed boom" in ev.embed_error

    # 3 retries (2m, 10m), then permanent failure
    for _ in range(3):
        job.run_after = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
        ingestion.process_next_job(db, services, now=datetime.now(UTC))
        job = db.get(Job, job_id)
    assert job.status == "failed"
    assert job.attempts == 4


def test_deferred_when_quota_insufficient(client, db, services, on):
    user, ev = _make_user_and_eval(db)
    # consume the daily quota so even the tiny embed estimate is blocked
    state = quota_state(db, user_id=user.id)
    db.add(UsageEvent(
        user_id=user.id, model="deepseek", kind="chat",
        cost_usd=state.daily_limit_usd, status="settled", usd_idr_rate=Decimal("18500"),
    ))
    db.commit()

    ingestion.ingest_evaluation(db, services, ev.id)
    db.refresh(ev)
    assert ev.embed_status == "deferred"
    assert ev.embed_after is not None
    state = quota_state(db, user_id=user.id)
    assert ev.embed_after == state.daily_reset_at  # daily is the blocker
    assert on.embed_calls == []  # embed_source NOT called
    assert ev.on_source_id is not None  # source still created (evaluation saved)
    assert db.get(Evaluation, ev.id) is not None  # evaluation still stored


def test_sweep_embeds_deferred_after_reset(client, db, services, on, monkeypatch):
    user, ev = _make_user_and_eval(db)
    state = quota_state(db, user_id=user.id)
    db.add(UsageEvent(
        user_id=user.id, model="deepseek", kind="chat",
        cost_usd=state.daily_limit_usd, status="settled", usd_idr_rate=Decimal("18500"),
    ))
    db.commit()
    ingestion.ingest_evaluation(db, services, ev.id)
    db.refresh(ev)
    assert ev.embed_status == "deferred"

    # quota resets (blocking usage removed) and embed_after has passed
    db.query(UsageEvent).filter(UsageEvent.user_id == user.id).delete()
    db.commit()
    ev.embed_after = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()

    monkeypatch.setattr(ingestion, "_sleep", lambda s: None)
    assert ingestion.embed_deferred(db, services, now=datetime.now(UTC)) == 1
    db.refresh(ev)
    assert ev.embed_status == "embedded"
    assert ev.embed_after is None
    assert on.embed_calls == [ev.on_source_id]
    # no duplicate source created on the deferred resume (still exactly one)
    assert sum(1 for c in on.calls if c[0] == "create_text_source") == 1


def test_sweep_removes_stale_reserved_usage(client, db, services):
    user, _ = _make_user_and_eval(db)
    stale = UsageEvent(
        user_id=user.id, model="m", kind="chat", status="reserved", cost_usd=Decimal("0.01"),
        created_at=datetime.now(UTC) - timedelta(minutes=20),
    )
    fresh = UsageEvent(
        user_id=user.id, model="m", kind="chat", status="reserved", cost_usd=Decimal("0.01"),
    )
    db.add_all([stale, fresh])
    db.commit()
    stale_id, fresh_id = stale.id, fresh.id

    ingestion.sweep(db, services, now=datetime.now(UTC))
    assert db.get(UsageEvent, stale_id) is None
    assert db.get(UsageEvent, fresh_id) is not None


def test_sweep_expires_subscriptions_and_anon(client, db, services):
    from app.models import AnonSession, Payment, Subscription

    user, _ = _make_user_and_eval(db)
    past = datetime.now(UTC) - timedelta(hours=30)
    now = datetime.now(UTC)

    anon = AnonSession(
        token_hash="a" * 64, ip="1.2.3.4",
        expires_at=past, created_at=past - timedelta(days=1),
    )
    payment = Payment(
        kind="donation", donor_email="d@example.com", amount_idr=50000,
        fee_direction="MERCHANT", locale="id", status="pending", created_at=past,
    )
    db.add_all([anon, payment])
    db.commit()
    db.refresh(payment)  # UUID is server-generated; populate before use
    sub = Subscription(
        user_id=user.id, payment_id=payment.id, tier="basic",
        period_start=now - timedelta(days=31), period_end=past, status="active",
    )
    db.add(sub)
    db.commit()

    ingestion.sweep(db, services, now=now)
    assert db.get(AnonSession, anon.id) is None
    assert db.get(Payment, payment.id).status == "expired"
    assert db.get(Subscription, user.id).status == "expired"