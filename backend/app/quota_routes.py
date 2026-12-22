"""Quota route: ``GET /api/quota`` for a logged-in user or an anon cookie.

An anon session is resolved but never created here (anon creation happens on
chat/rujukan writes via ``ensure_anon_principal``). No principal -> 401.
Pinned by the backend contract (section 16) and plan section 11.5.3.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth import deps
from app.db import get_db
from app.errors import ApiError
from app.quota import quota_state

router = APIRouter(prefix="/api")


@router.get("/quota")
def get_quota(request: Request, db: Session = Depends(get_db)) -> dict:
    principal = deps.get_principal(request, db)
    if principal.user_id is None and principal.anon_id is None:
        raise ApiError("login_required", 401)
    state = quota_state(
        db, user_id=principal.user_id, anon_id=principal.anon_id
    )
    return state.to_api()