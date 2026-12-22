"""Passwordless email magic link: token creation, verification, consumption.

Token security: a random 32-byte raw token; only its SHA-256 hex is stored in
``login_tokens``; the raw value is never logged; lookups compare with
``hmac.compare_digest``; each token is single-use and time-limited.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth.deps import coerce_ip
from app.config import get_settings
from app.errors import ApiError
from app.models import LoginToken

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MAGIC_PER_EMAIL_HOUR = 5
MAGIC_PER_IP_HOUR = 20


def normalize_email(email: str) -> str:
    return email.strip().lower()


def is_valid_email(email: str) -> bool:
    value = normalize_email(email)
    return 3 <= len(value) <= 254 and bool(EMAIL_RE.match(value))


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def create_token(
    db: Session, email: str, ip: str | None, user_agent: str | None
) -> tuple[LoginToken, str]:
    """Create a magic-link token under rate limits; returns ``(row, raw)``.

    Rate limits (counting ``login_tokens`` rows in the last hour):
    5/hour per email, 20/hour per IP. Any old open token for the email is
    invalidated (``used_at`` set) in the same transaction, satisfying the
    partial unique index ``login_tokens_one_open_per_email``.
    """
    now = _now()
    hour_ago = now - timedelta(hours=1)
    ip = coerce_ip(ip)

    if ip is not None:
        ip_count = db.scalar(
            select(func.count())
            .select_from(LoginToken)
            .where(LoginToken.ip == ip, LoginToken.created_at > hour_ago)
        )
        if (ip_count or 0) >= MAGIC_PER_IP_HOUR:
            raise ApiError(
                "rate_limited", 429,
                reset_at=(now + timedelta(hours=1)).isoformat(),
            )
    email_count = db.scalar(
        select(func.count())
        .select_from(LoginToken)
        .where(LoginToken.email == email, LoginToken.created_at > hour_ago)
    )
    if (email_count or 0) >= MAGIC_PER_EMAIL_HOUR:
        raise ApiError(
            "rate_limited", 429, reset_at=(now + timedelta(hours=1)).isoformat()
        )

    db.execute(
        update(LoginToken)
        .where(LoginToken.email == email, LoginToken.used_at.is_(None))
        .values(used_at=now)
    )

    raw = secrets.token_urlsafe(32)
    ttl_minutes = get_settings().magic_link_ttl_minutes
    token = LoginToken(
        email=email,
        token_hash=_hash(raw),
        expires_at=now + timedelta(minutes=ttl_minutes),
        ip=ip,
        user_agent=(user_agent[:500] if user_agent else None),
    )
    db.add(token)
    db.commit()
    db.refresh(token)
    return token, raw


def verify_token(db: Session, raw: str) -> LoginToken | None:
    """Return the token if unused, unexpired and hash matches; else None."""
    token = db.scalar(
        select(LoginToken).where(LoginToken.token_hash == _hash(raw))
    )
    if token is None:
        return None
    if token.used_at is not None:
        return None
    if token.expires_at <= _now():
        return None
    if not hmac.compare_digest(token.token_hash, _hash(raw)):
        return None
    return token


def consume_token(db: Session, token: LoginToken) -> None:
    token.used_at = _now()
    db.commit()