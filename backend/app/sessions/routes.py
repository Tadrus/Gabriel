"""Sessions routes: list/detail/patch/delete/search for owned chat sessions.

Ownership comes from the ``Principal`` (user_id or anon_id) resolved from the
session / anon cookie; anything not owned is a 404. Guests may own sessions.
The ``/search`` route is declared before ``/{id}`` so it is never swallowed.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.auth import deps
from app.db import get_db
from app.errors import ApiError
from app.models import ChatSession, Message

router = APIRouter(prefix="/api/sessions")


class TitleBody(BaseModel):
    title: str


def _owner_col(principal: deps.Principal):
    if principal.user_id is not None:
        return ChatSession.user_id == principal.user_id
    if principal.anon_id is not None:
        return ChatSession.anon_id == principal.anon_id
    return None


def _owned(session: ChatSession, principal: deps.Principal) -> bool:
    if principal.user_id is not None:
        return session.user_id == principal.user_id
    if principal.anon_id is not None:
        return session.anon_id == principal.anon_id
    return False


def _owned_session(db, session_id: uuid.UUID, principal: deps.Principal) -> ChatSession:
    session = db.get(ChatSession, session_id)
    if session is None or not _owned(session, principal):
        raise ApiError("not_found", 404)
    return session


def _counts(db, sessions: list[ChatSession]) -> dict[str, int]:
    ids = [s.id for s in sessions]
    result: dict[str, int] = {}
    if not ids:
        return result
    rows = db.execute(
        select(Message.session_id, func.count(Message.id))
        .where(Message.session_id.in_(ids))
        .group_by(Message.session_id)
    ).all()
    for sid, n in rows:
        result[str(sid)] = n
    return result


def _serialize(db, sessions: list[ChatSession]) -> list[dict]:
    counts = _counts(db, sessions)
    return [
        {
            "id": str(s.id),
            "title": s.title,
            "updated_at": s.updated_at.isoformat(),
            "message_count": counts.get(str(s.id), 0),
        }
        for s in sessions
    ]


@router.get("")
def list_sessions(request: Request, db=Depends(get_db)) -> list[dict]:
    principal = deps.get_principal(request, db)
    owner = _owner_col(principal)
    if owner is None:
        return []
    sessions = list(db.scalars(
        select(ChatSession).where(owner).order_by(ChatSession.updated_at.desc())
    ))
    return _serialize(db, sessions)


@router.get("/search")
def search_sessions(
    request: Request,
    q: str = Query(...),
    db=Depends(get_db),
) -> list[dict]:
    principal = deps.get_principal(request, db)
    owner = _owner_col(principal)
    if owner is None:
        return []
    pattern = f"%{q}%"
    content_matches = select(Message.session_id).where(Message.content.ilike(pattern))
    sessions = list(db.scalars(
        select(ChatSession)
        .where(
            owner,
            or_(ChatSession.title.ilike(pattern), ChatSession.id.in_(content_matches)),
        )
        .order_by(ChatSession.updated_at.desc())
    ))
    return _serialize(db, sessions)


@router.get("/{session_id}")
def get_session(
    session_id: uuid.UUID, request: Request, db=Depends(get_db),
) -> dict:
    principal = deps.get_principal(request, db)
    session = _owned_session(db, session_id, principal)
    messages = list(db.scalars(
        select(Message).where(Message.session_id == session.id)
        .order_by(Message.created_at)
    ))
    return {
        "id": str(session.id),
        "title": session.title,
        "summary": session.summary,
        "updated_at": session.updated_at.isoformat(),
        "messages": [
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "citations": m.citations,
                "trace": m.trace,
                "model": m.model,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    }


@router.patch("/{session_id}")
def patch_session(
    session_id: uuid.UUID, body: TitleBody, request: Request, db=Depends(get_db),
) -> dict:
    principal = deps.get_principal(request, db)
    session = _owned_session(db, session_id, principal)
    title = body.title.strip()
    if not title:
        raise ApiError("invalid_request", 422)
    if len(title) > 200:
        raise ApiError("too_long", 422)
    session.title = title
    db.commit()
    return {"id": str(session.id), "title": session.title}


@router.delete("/{session_id}")
def delete_session(
    session_id: uuid.UUID, request: Request, db=Depends(get_db),
) -> dict:
    principal = deps.get_principal(request, db)
    session = _owned_session(db, session_id, principal)
    db.delete(session)
    db.commit()
    return {"ok": True}