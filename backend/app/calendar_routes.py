"""Calendar routes: read-only preview of an evaluation's kind for a date."""
from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.calendar_rules import kind_for_date
from app.db import get_db
from app.errors import ApiError
from app.models import AnonSession, AuthSession

router = APIRouter(prefix="/api")

_COOKIE_SESSION = "gabriel_session"
_COOKIE_ANON = "gabriel_anon"


def require_principal(request: Request, db) -> None:
    """Allow a logged-in user or a valid anon cookie; else 401."""
    session_cookie = request.cookies.get(_COOKIE_SESSION)
    if session_cookie:
        token_hash = hashlib.sha256(session_cookie.encode()).hexdigest()
        sess = db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_hash,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(UTC),
            )
        )
        if sess is not None:
            return
    anon_cookie = request.cookies.get(_COOKIE_ANON)
    if anon_cookie:
        token_hash = hashlib.sha256(anon_cookie.encode()).hexdigest()
        anon = db.scalar(
            select(AnonSession).where(
                AnonSession.token_hash == token_hash,
                AnonSession.expires_at > datetime.now(UTC),
            )
        )
        if anon is not None:
            return
    raise ApiError("login_required", 401)


@router.get("/calendar/kind")
def calendar_kind(
    request: Request,
    date_str: str = Query(..., alias="date"),
    db=Depends(get_db),
) -> dict:
    require_principal(request, db)
    try:
        parsed = date.fromisoformat(date_str)
    except ValueError:
        raise ApiError("invalid_date", 422)
    return {"date": parsed.isoformat(), "kind": kind_for_date(parsed)}