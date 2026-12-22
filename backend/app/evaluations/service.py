"""Evaluation persistence: validation, upsert-per-date, and job enqueueing."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.calendar_rules import kind_for_date, today_wib
from app.config import EVAL_MAX_CHARS
from app.errors import ApiError
from app.models import Evaluation, Job

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

JOB_INGEST = "ingest_evaluation"
JOB_REINDEX = "reindex_evaluation"
JOB_DELETE_SOURCE = "delete_on_source"


@dataclass
class SaveResult:
    id: uuid.UUID
    kind: str
    embed_status: str
    replaced: bool


def _validate_title(title: str) -> str:
    title = title.strip()
    if not title:
        raise ApiError("invalid_request", 422)
    if len(title) > 200:
        raise ApiError("too_long", 422)
    return title


def _validate_content(content: str) -> str:
    content = content.strip()
    if not content:
        raise ApiError("invalid_request", 422)
    if len(content) > EVAL_MAX_CHARS:
        raise ApiError("too_long", 422)
    return content


def _validated_date(eval_date: date | None) -> date:
    if eval_date is None:
        return today_wib()
    if eval_date > today_wib():
        raise ApiError("invalid_date", 422)
    return eval_date


def save_evaluation(
    db: "Session", *, user_id: uuid.UUID, eval_date: date, title: str,
    content: str, created_via: str = "page", replace: bool = True,
) -> SaveResult:
    """Validate and upsert an evaluation for ``(user_id, eval_date)``.

    ``kind`` is always computed server-side. Replacing an existing row resets
    its embed status to ``pending`` and enqueues a reindex (source exists) or a
    fresh ingest.
    """
    del replace  # the tool layer decides existence; this always replaces
    eval_date = _validated_date(eval_date)
    title = _validate_title(title)
    content = _validate_content(content)
    kind = kind_for_date(eval_date)

    existing = db.scalar(
        select(Evaluation).where(
            Evaluation.user_id == user_id, Evaluation.eval_date == eval_date
        )
    )
    now = datetime.now(UTC)
    if existing is not None:
        existing.title = title
        existing.content = content
        existing.kind = kind
        existing.embed_status = "pending"
        existing.embed_error = None
        existing.embed_after = None
        existing.updated_at = now
        db.commit()
        db.refresh(existing)
        enqueue_ingest(db, existing.id, reindex=existing.on_source_id is not None)
        return SaveResult(
            id=existing.id, kind=existing.kind,
            embed_status=existing.embed_status, replaced=True,
        )

    evaluation = Evaluation(
        user_id=user_id, eval_date=eval_date, kind=kind, title=title,
        content=content, created_via=created_via, embed_status="pending",
    )
    db.add(evaluation)
    db.commit()
    db.refresh(evaluation)
    enqueue_ingest(db, evaluation.id, reindex=False)
    return SaveResult(
        id=evaluation.id, kind=evaluation.kind,
        embed_status=evaluation.embed_status, replaced=False,
    )


def get_evaluation(db: "Session", user_id: uuid.UUID, evaluation_id: uuid.UUID) -> Evaluation:
    evaluation = db.scalar(
        select(Evaluation).where(
            Evaluation.id == evaluation_id, Evaluation.user_id == user_id
        )
    )
    if evaluation is None:
        raise ApiError("not_found", 404)
    return evaluation


def list_evaluations(
    db: "Session", user_id: uuid.UUID, date_from: date | None = None,
    date_to: date | None = None, kind: str | None = None,
) -> list[Evaluation]:
    stmt = select(Evaluation).where(Evaluation.user_id == user_id)
    if date_from is not None:
        stmt = stmt.where(Evaluation.eval_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Evaluation.eval_date <= date_to)
    if kind is not None:
        stmt = stmt.where(Evaluation.kind == kind)
    stmt = stmt.order_by(Evaluation.eval_date.desc(), Evaluation.created_at.desc())
    return list(db.scalars(stmt))


def delete_evaluation(db: "Session", user_id: uuid.UUID, evaluation_id: uuid.UUID) -> None:
    evaluation = get_evaluation(db, user_id, evaluation_id)
    if evaluation.on_source_id is not None:
        _enqueue(db, JOB_DELETE_SOURCE, {"source_id": evaluation.on_source_id})
    db.delete(evaluation)
    db.commit()


def enqueue_ingest(
    db: "Session", evaluation_id: uuid.UUID, *, reindex: bool = False,
    run_after: datetime | None = None,
) -> None:
    kind = JOB_REINDEX if reindex else JOB_INGEST
    _enqueue(db, kind, {"evaluation_id": str(evaluation_id)}, run_after=run_after)


def evaluation_source_ids(db: "Session", user_id: uuid.UUID) -> dict[str, Evaluation]:
    """Map ``on_source_id`` -> Evaluation for a user's non-null sources."""
    rows = db.scalars(
        select(Evaluation).where(
            Evaluation.user_id == user_id, Evaluation.on_source_id.is_not(None)
        )
    )
    result: dict[str, Evaluation] = {}
    for ev in rows:
        if ev.on_source_id is not None:
            result[ev.on_source_id] = ev
    return result


def _enqueue(
    db: "Session", kind: str, payload: dict, *, run_after: datetime | None = None,
) -> None:
    job = Job(
        kind=kind,
        payload=payload,
        status="queued",
        run_after=run_after if run_after is not None else datetime.now(UTC),
    )
    db.add(job)
    db.commit()