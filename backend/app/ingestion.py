"""DB-backed background ingestion: evaluation sources -> Open Notebook + embedding.

Jobs are rows in ``jobs``; the worker claims them with ``FOR UPDATE SKIP
LOCKED``, runs them, and either finishes them or requeues with exponential
backoff on ON failure. Embedding is never a hard quota gate: when the quota is
insufficient the evaluation stays saved and the embed is deferred until the
next daily or weekly reset.
"""
from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update

from app.errors import ApiError
from app.models import AnonSession, Evaluation, Job, OnNotebook, Payment, Subscription, UsageEvent
from app.on_client import ONError
from app.pricing import embed_cost_usd, estimate_tokens
from app.quota import quota_state, release, reserve, settle

logger = logging.getLogger(__name__)

_sleep = time.sleep  # monkeypatchable in tests

_BACKOFF_SECONDS = [30, 120, 600]  # 30s / 2m / 10m for retries 1..3
_SOURCE_STATUS_TIMEOUT = 120.0
_SOURCE_STATUS_POLL = 2.0
_EMBED_POLL_TIMEOUT = 300.0
_EMBED_POLL = 2.0
_MAX_EMBED_ERROR = 1000
_MAX_ATTEMPTS = len(_BACKOFF_SECONDS) + 1  # 1 initial + 3 retries


# ---------------------------------------------------------------------------
# Job queue primitives
# ---------------------------------------------------------------------------
def enqueue(db, kind: str, payload: dict, run_after: datetime | None = None) -> int:
    job = Job(
        kind=kind,
        payload=payload,
        status="queued",
        run_after=run_after if run_after is not None else datetime.now(UTC),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job.id


def claim_job(db, now=None) -> Job | None:
    now = now if now is not None else datetime.now(UTC)
    job = db.scalar(
        select(Job)
        .where(Job.status == "queued", Job.run_after <= now)
        .order_by(Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    db.commit()
    db.refresh(job)
    return job


def finish_job(db, job: Job, error: str | None = None) -> None:
    job.status = "failed" if error else "done"
    if error:
        job.last_error = error
    job.updated_at = datetime.now(UTC)
    db.commit()


# ---------------------------------------------------------------------------
# Ingestion pipeline
# ---------------------------------------------------------------------------
def run_job(db, services, job: Job) -> None:
    kind = job.kind
    payload = job.payload or {}
    if kind in ("ingest_evaluation", "reindex_evaluation"):
        ingest_evaluation(
            db, services, payload["evaluation_id"], reindex=(kind == "reindex_evaluation")
        )
    elif kind == "delete_on_source":
        _delete_source(db, services, payload.get("source_id"))
    else:  # unknown job kinds are drained as failures, never retried
        raise ApiError("invalid_request", 400)


def process_next_job(db, services, now=None) -> bool:
    job = claim_job(db, now=now)
    if job is None:
        return False
    try:
        run_job(db, services, job)
    except Exception as exc:  # noqa: BLE001 - worker must survive any failure
        _on_job_failure(db, services, job, exc)
    return True


def _on_job_failure(db, services, job: Job, exc: Exception) -> None:
    error = str(exc)
    if len(error) > _MAX_EMBED_ERROR:
        error = error[:_MAX_EMBED_ERROR]
    _mark_evaluation_failed(db, job, error)
    if job.attempts <= len(_BACKOFF_SECONDS):
        backoff = _BACKOFF_SECONDS[job.attempts - 1]
        job.status = "queued"
        job.run_after = datetime.now(UTC) + timedelta(seconds=backoff)
        job.last_error = error
        job.updated_at = datetime.now(UTC)
        db.commit()
    else:
        finish_job(db, job, error=error)


def _mark_evaluation_failed(db, job: Job, error: str) -> None:
    if job.kind not in ("ingest_evaluation", "reindex_evaluation"):
        return
    evaluation_id = (job.payload or {}).get("evaluation_id")
    if not evaluation_id:
        return
    ev = db.get(Evaluation, evaluation_id)
    if ev is not None and ev.embed_status != "embedded":
        ev.embed_status = "failed"
        ev.embed_error = error
        db.commit()


def ingest_evaluation(
    db, services, evaluation_id, *, reindex: bool = False, now=None,
) -> None:
    """Ensure a notebook, create/link the source, then embed or defer."""
    ev = db.get(Evaluation, evaluation_id)
    if ev is None:
        return
    settings = services.settings
    notebook_id = _ensure_notebook(db, services, ev.user_id)

    if reindex and ev.on_source_id is not None:
        _delete_source(db, services, ev.on_source_id)
        ev.on_source_id = None
        db.commit()

    if ev.on_source_id is None:
        header = f"EVALUASI {ev.kind.upper()} — {ev.eval_date.isoformat()}\n\n"
        title = f"Evaluasi {ev.kind} {ev.eval_date.isoformat()}"
        source_id = services.on.create_text_source(notebook_id, title, header + ev.content)
        ev.on_source_id = source_id
        ev.embed_status = "pending"
        db.commit()
        services.on.link_source(notebook_id, source_id)
        _poll_source_status(db, services, source_id)

    _embed(db, services, ev)


def _ensure_notebook(db, services, user_id) -> str:
    row = db.get(OnNotebook, user_id)
    if row is not None:
        return row.on_notebook_id
    notebook_id = services.on.create_notebook(
        f"Gabriel — {user_id}", description="Evaluasi pribadi"
    )
    db.add(OnNotebook(user_id=user_id, on_notebook_id=notebook_id))
    db.commit()
    return notebook_id


def _delete_source(db, services, source_id: str | None) -> None:
    if not source_id:
        return
    services.on.delete_source(source_id)


def _poll_source_status(db, services, source_id: str) -> None:
    deadline = datetime.now(UTC) + timedelta(seconds=_SOURCE_STATUS_TIMEOUT)
    while True:
        status = services.on.source_status(source_id)
        if status.get("status") == "completed":
            return
        if status.get("status") == "failed":
            raise ONError(status.get("error") or "source processing failed")
        if datetime.now(UTC) >= deadline:
            raise ONError("source status poll timed out")
        _sleep(_SOURCE_STATUS_POLL)


def _embed(db, services, ev: Evaluation) -> None:
    settings = services.settings
    content = ev.content
    est = embed_cost_usd(estimate_tokens(content))
    state = quota_state(db, user_id=ev.user_id)
    blocking = state.blocking_window(est)
    if blocking is not None:
        ev.embed_status = "deferred"
        ev.embed_after = state.daily_reset_at if blocking == "daily" else state.weekly_reset_at
        ev.embed_error = None
        db.commit()
        return

    source_id = ev.on_source_id
    if source_id is None:
        raise ONError("evaluation has no ON source to embed")
    event_id = reserve(
        db, user_id=ev.user_id, model=settings.embed_model,
        kind="embed", estimate_usd=est,
    )
    try:
        services.on.embed_source(source_id)
        _poll_embedded(db, services, source_id)
    except ONError:
        release(db, event_id)
        raise
    settle(
        db, event_id, input_tokens=estimate_tokens(content),
        cached_tokens=0, output_tokens=0, cost_usd=est,
    )
    ev.embed_status = "embedded"
    ev.embed_error = None
    ev.embed_after = None
    db.commit()


def _poll_embedded(db, services, source_id: str) -> None:
    deadline = datetime.now(UTC) + timedelta(seconds=_EMBED_POLL_TIMEOUT)
    while True:
        if services.on.source_embedded(source_id):
            return
        if datetime.now(UTC) >= deadline:
            raise ONError("embedding poll timed out")
        _sleep(_EMBED_POLL)


def embed_deferred(db, services, now=None) -> int:
    """Re-run deferred evaluations whose ``embed_after`` has passed."""
    now = now if now is not None else datetime.now(UTC)
    rows = list(
        db.scalars(
            select(Evaluation).where(
                Evaluation.embed_status == "deferred",
                Evaluation.embed_after.is_not(None),
                Evaluation.embed_after <= now,
            )
        )
    )
    count = 0
    for ev in rows:
        ev.embed_status = "pending"
        ev.embed_after = None
        db.commit()
        try:
            ingest_evaluation(db, services, ev.id, reindex=False, now=now)
            count += 1
        except Exception:  # noqa: BLE001 - a single deferral failure must not abort the sweep
            logger.exception("deferred embed failed for evaluation %s", ev.id)
    return count


# ---------------------------------------------------------------------------
# Sweeps
# ---------------------------------------------------------------------------
def sweep(db, services, now=None) -> None:
    now = now if now is not None else datetime.now(UTC)
    embed_deferred(db, services, now=now)

    # Expired anon sessions (cascade clears children).
    db.execute(delete(AnonSession).where(AnonSession.expires_at < now))
    db.commit()

    # Stale reserved usage_events older than 10 minutes.
    db.execute(
        delete(UsageEvent).where(
            UsageEvent.status == "reserved", UsageEvent.created_at < now - timedelta(minutes=10)
        )
    )
    db.commit()

    # Pending payments older than 24h -> expired.
    db.execute(
        update(Payment)
        .where(Payment.status == "pending", Payment.created_at < now - timedelta(hours=24))
        .values(status="expired")
    )
    db.commit()

    # Subscriptions past period_end -> expired.
    db.execute(
        update(Subscription)
        .where(Subscription.status == "active", Subscription.period_end <= now)
        .values(status="expired")
    )
    db.commit()


