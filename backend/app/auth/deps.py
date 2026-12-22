"""Auth dependencies: cookie → principal resolution and anon helpers.

The user identity comes only from the ``gabriel_session`` cookie (hash stored
in ``sessions``); the guest identity from the ``gabriel_anon`` cookie (hash in
``anon_sessions``). Never from a request body.

Anon sessions are created on the first *write* request (chat/rujukan) via
``ensure_anon_principal``; the raw token is parked on ``request.state.new_anon_token``
so the route can attach the cookie with ``attach_anon_cookie``.
"""
from __future__ import annotations

import hashlib
import ipaddress
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError
from app.models import AnonSession, AuthSession, ChatSession, UsageEvent, User
from app.quota import week_bounds

COOKIE_SESSION = "gabriel_session"
COOKIE_ANON = "gabriel_anon"
COOKIE_OAUTH = "gabriel_oauth_state"

ANON_TTL_HOURS = 24
ANON_MAX_CREATED_PER_IP = 3          # per 24h
ANON_MAX_ACTIVE_PER_IP = 2
ANON_MAX_USAGE_PER_IP_HOUR = 20


def _now() -> datetime:
    return datetime.now(UTC)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def coerce_ip(value: str | None) -> str | None:
    """Return ``value`` if it is a valid IP literal, else None.

    The DB columns are ``inet``, so a non-IP string (e.g. TestClient's
    ``request.client.host == "testclient"``) must not be stored.
    """
    if not value:
        return None
    try:
        ipaddress.ip_address(value)
        return value
    except ValueError:
        return None


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID | None = None
    anon_id: uuid.UUID | None = None

    @property
    def is_anon(self) -> bool:
        return self.anon_id is not None

    @property
    def is_user(self) -> bool:
        return self.user_id is not None

    def require_user(self) -> uuid.UUID:
        if self.user_id is None:
            raise ApiError("login_required", 401)
        return self.user_id


def set_cookie(
    response: Response, name: str, value: str, max_age: int, settings: Settings
) -> None:
    response.set_cookie(
        key=name,
        value=value,
        max_age=max_age,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.public_base_url.startswith("https"),
    )


def clear_cookie(response: Response, name: str) -> None:
    response.delete_cookie(key=name, path="/")


def current_user(request: Request, db: Session) -> User | None:
    """Return the user for a valid, non-revoked, non-expired session cookie."""
    raw = request.cookies.get(COOKIE_SESSION)
    if not raw:
        return None
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(raw),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > _now(),
        )
    )
    if session is None:
        return None
    user = db.get(User, session.user_id)
    if user is None:
        return None
    try:  # touch last_seen best-effort; never fail the request over it
        session.last_seen_at = _now()
        db.commit()
    except Exception:
        db.rollback()
    return user


def anon_from_cookie(request: Request, db: Session) -> AnonSession | None:
    """Resolve a valid (unmerged, unexpired) anon session from the cookie."""
    raw = request.cookies.get(COOKIE_ANON)
    if not raw:
        return None
    now = _now()
    return db.scalar(
        select(AnonSession).where(
            AnonSession.token_hash == hash_token(raw),
            AnonSession.merged_into_user_id.is_(None),
            AnonSession.expires_at > now,
        )
    )


def get_principal(request: Request, db: Session) -> Principal:
    """User first, else anon cookie, else an empty principal."""
    user = current_user(request, db)
    if user is not None:
        return Principal(user_id=user.id)
    anon = anon_from_cookie(request, db)
    if anon is not None:
        return Principal(anon_id=anon.id)
    return Principal()


def ensure_anon_principal(request: Request, db: Session) -> Principal:
    """Return a user principal, else refresh an anon cookie, else create one.

    On creation, the raw token is stored on ``request.state.new_anon_token``.
    """
    user = current_user(request, db)
    if user is not None:
        return Principal(user_id=user.id)
    anon = anon_from_cookie(request, db)
    if anon is not None:
        now = _now()
        anon.last_seen_at = now
        anon.expires_at = now + timedelta(hours=ANON_TTL_HOURS)
        db.commit()
        return Principal(anon_id=anon.id)
    ip = coerce_ip(request.client.host if request.client else None)
    user_agent = request.headers.get("user-agent")
    check_anon_rate(db, ip)
    raw = secrets.token_urlsafe(32)
    now = _now()
    anon = AnonSession(
        token_hash=hash_token(raw),
        ip=ip,
        user_agent=(user_agent[:500] if user_agent else None),
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(hours=ANON_TTL_HOURS),
    )
    db.add(anon)
    db.commit()
    db.refresh(anon)
    request.state.new_anon_token = raw
    return Principal(anon_id=anon.id)


def attach_anon_cookie(response: Response, request: Request) -> None:
    raw = getattr(request.state, "new_anon_token", None)
    if raw:
        settings = request.app.state.services.settings
        set_cookie(response, COOKIE_ANON, raw, ANON_TTL_HOURS * 3600, settings)


def _raise_anon_limit(reset_at: datetime) -> None:
    raise ApiError(
        "anon_limit", 429, login_required=True, window="weekly",
        reset_at=reset_at.isoformat(),
    )


def check_anon_rate(db: Session, ip: str | None, now: datetime | None = None) -> None:
    """Guest rate limits, keyed by IP. Violations raise ``anon_limit`` 429."""
    now = now or _now()
    if not ip:
        return
    _, week_end = week_bounds(now)

    created_24h = db.scalar(
        select(func.count())
        .select_from(AnonSession)
        .where(AnonSession.ip == ip, AnonSession.created_at > now - timedelta(hours=24))
    )
    if (created_24h or 0) >= ANON_MAX_CREATED_PER_IP:
        _raise_anon_limit(week_end)

    active = db.scalar(
        select(func.count())
        .select_from(AnonSession)
        .where(
            AnonSession.ip == ip,
            AnonSession.expires_at > now,
            AnonSession.merged_into_user_id.is_(None),
        )
    )
    if (active or 0) >= ANON_MAX_ACTIVE_PER_IP:
        _raise_anon_limit(week_end)

    usage_hour = db.scalar(
        select(func.count())
        .select_from(UsageEvent)
        .join(AnonSession, UsageEvent.anon_id == AnonSession.id)
        .where(AnonSession.ip == ip, UsageEvent.created_at > now - timedelta(hours=1))
    )
    if (usage_hour or 0) >= ANON_MAX_USAGE_PER_IP_HOUR:
        _raise_anon_limit(week_end)


def merge_anon_into_user(db: Session, anon_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Move anon chat sessions to the user and mark the anon session merged.

    Single transaction: chat_sessions.anon_id → user_id, then the anon session
    is recorded as merged (and therefore no longer resolvable from the cookie).
    """
    db.execute(
        update(ChatSession)
        .where(ChatSession.anon_id == anon_id)
        .values(user_id=user_id, anon_id=None)
    )
    now = _now()
    db.execute(
        update(AnonSession)
        .where(AnonSession.id == anon_id)
        .values(merged_into_user_id=user_id, merged_at=now)
    )
    db.commit()