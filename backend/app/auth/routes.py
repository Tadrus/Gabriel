"""Auth routes: email magic link, verify, Google OIDC, me, logout.

Behavior pinned by the backend contract (section 10) and plan section 5:
``POST /api/auth/email`` always 200 for a valid-format email; ``POST
/api/auth/verify`` is single-use and upserts the user; Google links by
``google_sub`` then email; session cookie ``gabriel_session`` is httponly /
samesite=lax / path=/ / secure iff the public base URL is https.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import deps, google as google_auth
from app.auth import magic_link
from app.config import LOCALES, TZ_NAME
from app.db import get_db
from app.errors import ApiError
from app.mail_templates import render as render_mail
from app.models import AuthSession, User
from app.quota import quota_state
from app.services import get_services

router = APIRouter(prefix="/api/auth")


class EmailBody(BaseModel):
    email: str


class VerifyBody(BaseModel):
    token: str


class MePatchBody(BaseModel):
    locale: str


def _user_dict(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "locale": user.locale,
        "timezone": TZ_NAME,
    }


def _session_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _create_session(db: Session, user_id, ttl_days: int) -> str:
    raw = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    session = AuthSession(
        user_id=user_id,
        token_hash=_session_hash(raw),
        expires_at=now + timedelta(days=ttl_days),
    )
    db.add(session)
    return raw


def _merge_anon(request: Request, db: Session, user_id) -> bool:
    anon = deps.anon_from_cookie(request, db)
    if anon is None:
        return False
    deps.merge_anon_into_user(db, anon.id, user_id)
    return True


@router.post("/email")
def email_link(
    body: EmailBody,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    email = magic_link.normalize_email(body.email)
    if not magic_link.is_valid_email(email):
        raise ApiError("invalid_request", 422)

    services = get_services(request)
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    _, raw = magic_link.create_token(db, email, ip, user_agent)

    user = db.scalar(select(User).where(User.email == email))
    locale = user.locale if user is not None else "id"
    link = services.settings.public_base_url + "/verify?token=" + raw
    subject, mail_body = render_mail("magic", locale, link=link)
    try:
        services.mailer.send(email, subject, mail_body)
    except Exception:
        # Never leak whether an address is registered; the link is best-effort.
        pass
    return {"ok": True}


@router.post("/verify")
def verify(
    body: VerifyBody,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    services = get_services(request)
    token = magic_link.verify_token(db, body.token)
    if token is None:
        raise ApiError("invalid_token", 401)
    magic_link.consume_token(db, token)

    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.email == token.email))
    if user is None:
        user = User(email=token.email, locale="id")
        db.add(user)
        db.flush()
    if user.email_verified_at is None:
        user.email_verified_at = now

    raw = _create_session(db, user.id, services.settings.session_ttl_days)
    merged = _merge_anon(request, db, user.id)

    db.commit()
    db.refresh(user)

    deps.set_cookie(
        response, deps.COOKIE_SESSION, raw,
        services.settings.session_ttl_days * 86400, services.settings,
    )
    if merged:
        deps.clear_cookie(response, deps.COOKIE_ANON)
    return {"ok": True, "user": _user_dict(user), "merged": merged}


@router.get("/google/start")
def google_start(request: Request) -> RedirectResponse:
    services = get_services(request)
    state = secrets.token_urlsafe(16)
    verifier = secrets.token_urlsafe(32)
    url = google_auth.build_auth_url(services.settings, state, verifier)
    signed = google_auth.sign_state(
        services.settings, {"state": state, "verifier": verifier}
    )
    redirect = RedirectResponse(url, status_code=302)
    deps.set_cookie(redirect, deps.COOKIE_OAUTH, signed, 600, services.settings)
    return redirect


@router.get("/google/callback")
def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    services = get_services(request)
    signed = request.cookies.get(deps.COOKIE_OAUTH)
    payload = google_auth.unsign_state(services.settings, signed or "")
    if payload is None or payload.get("state") != state:
        raise ApiError("invalid_token", 401)

    info = google_auth.exchange_and_verify(
        services.settings, code, payload.get("verifier")
    )
    if not info.get("email_verified"):
        raise ApiError("email_not_verified", 403)

    now = datetime.now(UTC)
    email = (info.get("email") or "").strip().lower()
    user = db.scalar(select(User).where(User.google_sub == info["sub"]))
    if user is None and email:
        user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, locale="id")
        db.add(user)
        db.flush()
    user.google_sub = info["sub"]
    if email:
        user.email = email
    if user.email_verified_at is None:
        user.email_verified_at = now

    raw = _create_session(db, user.id, services.settings.session_ttl_days)
    merged = _merge_anon(request, db, user.id)

    db.commit()
    db.refresh(user)

    redirect = RedirectResponse(
        services.settings.public_base_url + "/app/chat", status_code=302
    )
    deps.clear_cookie(redirect, deps.COOKIE_OAUTH)
    deps.set_cookie(
        redirect, deps.COOKIE_SESSION, raw,
        services.settings.session_ttl_days * 86400, services.settings,
    )
    if merged:
        deps.clear_cookie(redirect, deps.COOKIE_ANON)
    return redirect


@router.get("/me")
def me(request: Request, db: Session = Depends(get_db)) -> dict:
    user = deps.current_user(request, db)
    if user is not None:
        return {"user": _user_dict(user), "anon": False, "anon_quota": None}
    anon = deps.anon_from_cookie(request, db)
    if anon is not None:
        state = quota_state(db, anon_id=anon.id)
        return {"user": None, "anon": True, "anon_quota": state.to_anon()}
    return {"user": None, "anon": False, "anon_quota": None}


@router.patch("/me")
def patch_me(
    body: MePatchBody,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    user = deps.current_user(request, db)
    if user is None:
        raise ApiError("login_required", 401)
    if body.locale not in LOCALES:
        raise ApiError("invalid_request", 422)
    user.locale = body.locale
    db.commit()
    return {"ok": True, "locale": body.locale}


@router.post("/logout")
def logout(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> dict:
    raw = request.cookies.get(deps.COOKIE_SESSION)
    if raw:
        session = db.scalar(
            select(AuthSession).where(AuthSession.token_hash == _session_hash(raw))
        )
        if session is not None and session.revoked_at is None:
            session.revoked_at = datetime.now(UTC)
            db.commit()
    deps.clear_cookie(response, deps.COOKIE_SESSION)
    return {"ok": True}