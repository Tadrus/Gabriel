"""Test data builders."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.models import AnonSession, AuthSession, User


def create_user(db, email="a@example.com", locale="id") -> User:
    user = User(email=email, locale=locale)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_session_token(db, user) -> str:
    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    session = AuthSession(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    db.add(session)
    db.commit()
    return raw


def auth_cookies(token: str) -> dict:
    return {"gabriel_session": token}


def create_anon(db, ip="1.2.3.4") -> tuple[AnonSession, str]:
    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    session = AnonSession(
        token_hash=token_hash,
        ip=ip,
        expires_at=datetime.now(UTC) + timedelta(hours=24),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session, raw


def fake_result(content="", tool_calls=None, **usage):
    from app.agent.llm import LLMResult

    return LLMResult(
        content=content,
        tool_calls=tool_calls or [],
        model=usage.pop("model", "fake-model"),
        input_tokens=usage.pop("input_tokens", 100),
        cached_tokens=usage.pop("cached_tokens", 20),
        output_tokens=usage.pop("output_tokens", 50),
    )