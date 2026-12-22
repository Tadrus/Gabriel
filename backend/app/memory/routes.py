"""Memory store (two stores per user) plus the memory routes.

Two stores per user: ``user`` (facts about the user, budget 1500) and
``notes`` (agent notes, budget 2000 — the DB hard cap). Every change writes
the previous content into ``memory_revisions`` before updating ``memories``.

Routes:
    GET /api/memory  -> current state (login required)
    PUT /api/memory  -> clear both stores (records revisions), returns state

The agent ``memory`` tool drives ``apply_memory_op`` directly.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.config import MEMORY_LIMITS
from app.db import get_db
from app.errors import ApiError
from app.models import Memory, MemoryRevision, User

router = APIRouter(prefix="/api")


def get_memory(db: Session, user_id: uuid.UUID) -> dict:
    rows = db.scalars(select(Memory).where(Memory.user_id == user_id)).all()
    by_store = {m.store: m for m in rows}
    out: dict = {}
    for store, limit in MEMORY_LIMITS.items():
        m = by_store.get(store)
        content = m.content if m is not None else ""
        out[store] = {"content": content, "used": len(content), "limit": limit}
    return out


def _get_or_create(db: Session, user_id: uuid.UUID, store: str) -> Memory:
    m = db.scalar(
        select(Memory).where(Memory.user_id == user_id, Memory.store == store)
    )
    if m is None:
        m = Memory(user_id=user_id, store=store, content="")
        db.add(m)
        db.flush()
    return m


def _record_revision(db: Session, user_id: uuid.UUID, store: str, content: str) -> None:
    if not content:
        return
    db.add(MemoryRevision(user_id=user_id, store=store, content=content))


def apply_memory_op(
    db: Session,
    user_id: uuid.UUID,
    store: str,
    action: str,
    content: str | None = None,
    old_text: str | None = None,
) -> dict:
    """Apply add / patch / remove to a store under its budget.

    Returns the full memory state on success; on a budget violation returns
    ``{"ok": False, "error": "budget_exceeded", "used": n, "limit": n}`` and on
    a missing ``old_text`` returns ``{"ok": False, "error": "not_found"}``.
    """
    if store not in MEMORY_LIMITS:
        raise ApiError("invalid_request", 422)

    memory = _get_or_create(db, user_id, store)
    current = memory.content
    limit = MEMORY_LIMITS[store]

    if action == "add":
        if not content:
            raise ApiError("invalid_request", 422)
        new_content = content if not current else current + "\n" + content
    elif action == "patch":
        if old_text is None or content is None:
            raise ApiError("invalid_request", 422)
        if old_text not in current:
            return {"ok": False, "error": "not_found"}
        new_content = current.replace(old_text, content, 1)
    elif action == "remove":
        if old_text is None:
            raise ApiError("invalid_request", 422)
        if old_text not in current:
            return {"ok": False, "error": "not_found"}
        new_content = current.replace(old_text, "", 1)
    else:
        raise ApiError("invalid_request", 422)

    if len(new_content) > limit:
        return {
            "ok": False, "error": "budget_exceeded",
            "used": len(new_content), "limit": limit,
        }

    _record_revision(db, user_id, store, current)
    memory.content = new_content
    memory.updated_at = datetime.now(UTC)
    db.commit()
    return get_memory(db, user_id)


def clear_memory(db: Session, user_id: uuid.UUID) -> None:
    rows = db.scalars(select(Memory).where(Memory.user_id == user_id)).all()
    now = datetime.now(UTC)
    for m in rows:
        if m.content:
            _record_revision(db, user_id, m.store, m.content)
            m.content = ""
            m.updated_at = now
    db.commit()


def _require_user(request: Request, db: Session) -> User:
    user = current_user(request, db)
    if user is None:
        raise ApiError("login_required", 401)
    return user


@router.get("/memory")
def memory_get(request: Request, db: Session = Depends(get_db)) -> dict:
    user = _require_user(request, db)
    return get_memory(db, user.id)


@router.put("/memory")
def memory_put(request: Request, db: Session = Depends(get_db)) -> dict:
    user = _require_user(request, db)
    clear_memory(db, user.id)
    return get_memory(db, user.id)