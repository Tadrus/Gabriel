"""Guest (anon) session tests: creation, rate limits, merge on login, expiry.

The chat/rujukan routers that *create* an anon session land in their own
agents' work, so the anon mechanism is exercised here through the auth deps
(``ensure_anon_principal``/``check_anon_rate``/``merge_anon_into_user``), the
``/api/auth/*`` routes and the memory route's 401 gate — all owned by this
auth/memory work.
"""
from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.auth import deps
from app.auth.deps import Principal, ensure_anon_principal
from app.errors import ApiError
from app.models import AnonSession, ChatSession, UsageEvent, User
from app.quota import ensure_headroom
from tests.helpers import create_anon


def _anon_hash(i: int) -> str:
    return hashlib.sha256(f"anon-{i}".encode()).hexdigest()


def _expired_session(i: int, ip="1.2.3.4") -> AnonSession:
    now = datetime.now(UTC)
    return AnonSession(
        token_hash=_anon_hash(i), ip=ip,
        created_at=now - timedelta(hours=2),
        expires_at=now - timedelta(hours=1),
    )


def _req(ip="1.2.3.4", cookies=None, services=None):
    return SimpleNamespace(
        client=SimpleNamespace(host=ip),
        headers={},
        cookies=cookies or {},
        state=SimpleNamespace(),
        app=SimpleNamespace(state=SimpleNamespace(services=services)),
    )


def _cookie_req(raw, services):
    return _req(cookies={deps.COOKIE_ANON: raw}, services=services)


# --------------------------------------------------------------------------- #
# anon gates (memory route is owned here; other protected routers are stubs)
# --------------------------------------------------------------------------- #
def test_memory_anon_401(client):
    r = client.get("/api/memory")
    assert r.status_code == 401
    assert r.json()["code"] == "login_required"


def test_me_no_principal(client):
    assert client.get("/api/auth/me").json() == {
        "user": None, "anon": False, "anon_quota": None,
    }


def test_principal_require_user_401():
    with pytest.raises(ApiError) as ei:
        Principal().require_user()
    assert ei.value.code == "login_required"
    assert ei.value.status == 401


def test_me_anon_shape(client, db, services):
    anon, raw = create_anon(db, ip="1.2.3.4")
    r = client.get("/api/auth/me", cookies={deps.COOKIE_ANON: raw})
    body = r.json()
    assert body["user"] is None
    assert body["anon"] is True
    assert body["anon_quota"]["weekly"]["remaining_pct"] == 100
    assert "reset_at" in body["anon_quota"]["daily"]
    assert anon.id is not None


# --------------------------------------------------------------------------- #
# anon creation + cookie attach (what chat/rujukan use)
# --------------------------------------------------------------------------- #
def test_ensure_anon_principal_creates_and_attaches(db, services):
    req = _req(services=services)
    principal = ensure_anon_principal(req, db)
    assert principal.is_anon
    assert principal.anon_id is not None
    assert getattr(req.state, "new_anon_token", None)

    from fastapi import Response

    resp = Response()
    deps.attach_anon_cookie(resp, req)
    headers = {k.lower(): v for k, v in resp.headers.items()}
    assert deps.COOKIE_ANON in headers.get("set-cookie", "")


def test_ensure_anon_principal_refreshes_existing(db, services):
    anon, raw = create_anon(db, ip="1.2.3.4")
    original_expiry = anon.expires_at
    req = _cookie_req(raw, services)
    principal = ensure_anon_principal(req, db)
    assert principal.anon_id == anon.id
    db.refresh(anon)
    assert anon.expires_at > original_expiry  # extended


def test_ensure_anon_principal_rate_limited(db, services):
    """Creating anon sessions per IP is capped (the 2-active rule blocks a 3rd)."""
    req = _req(services=services)
    assert ensure_anon_principal(req, db).is_anon
    assert ensure_anon_principal(req, db).is_anon
    with pytest.raises(ApiError) as ei:
        ensure_anon_principal(req, db)
    assert ei.value.code == "anon_limit"
    assert ei.value.status == 429
    assert ei.value.extra["login_required"] is True
    assert ei.value.extra["window"] == "weekly"
    assert "reset_at" in ei.value.extra


# --------------------------------------------------------------------------- #
# check_anon_rate limits
# --------------------------------------------------------------------------- #
def test_check_anon_rate_created_24h(db):
    # three expired-but-recently-created sessions -> created-24h rule trips
    for i in range(3):
        db.add(_expired_session(i))
    db.commit()
    with pytest.raises(ApiError) as ei:
        deps.check_anon_rate(db, "1.2.3.4")
    assert ei.value.code == "anon_limit"


def test_check_anon_rate_active_per_ip(db):
    now = datetime.now(UTC)
    for i in range(2):
        db.add(AnonSession(token_hash=_anon_hash(100 + i), ip="1.2.3.4",
                           expires_at=now + timedelta(hours=24)))
    db.commit()
    with pytest.raises(ApiError) as ei:
        deps.check_anon_rate(db, "1.2.3.4")
    assert ei.value.code == "anon_limit"


def test_check_anon_rate_usage_per_hour(db):
    anon = AnonSession(token_hash=_anon_hash(200), ip="1.2.3.4",
                       expires_at=datetime.now(UTC) + timedelta(hours=24))
    db.add(anon)
    db.commit()
    for _ in range(20):
        db.add(UsageEvent(anon_id=anon.id, model="m", kind="chat",
                          cost_usd=Decimal("0.000001")))
    db.commit()
    with pytest.raises(ApiError) as ei:
        deps.check_anon_rate(db, "1.2.3.4")
    assert ei.value.code == "anon_limit"


def test_check_anon_rate_ok_under_limits(db):
    deps.check_anon_rate(db, "9.9.9.9")  # no rows -> no error


# --------------------------------------------------------------------------- #
# anon quota exhaustion -> anon_limit with login_required
# --------------------------------------------------------------------------- #
def test_anon_quota_exhausted_has_login_required(db):
    anon, _ = create_anon(db, ip="1.2.3.4")
    db.add(UsageEvent(anon_id=anon.id, model="m", kind="chat",
                      cost_usd=Decimal("0.01"), status="settled"))
    db.commit()
    with pytest.raises(ApiError) as ei:
        ensure_headroom(db, anon_id=anon.id, estimate_usd=Decimal("0.0001"))
    assert ei.value.code == "anon_limit"
    assert ei.value.status == 429
    assert ei.value.extra["login_required"] is True
    assert ei.value.extra["window"] in ("daily", "weekly")
    assert "reset_at" in ei.value.extra


# --------------------------------------------------------------------------- #
# merge on login (end-to-end through the magic-link flow)
# --------------------------------------------------------------------------- #
def _login_with_anon_cookie(client, db, mailer, email, anon_raw):
    client.cookies.set(deps.COOKIE_ANON, anon_raw)
    r = client.post("/api/auth/email", json={"email": email})
    assert r.status_code == 200, r.text
    body = mailer.sent[-1]["body"]
    raw = re.search(r"token=([A-Za-z0-9_-]+)", body).group(1)
    return client.post("/api/auth/verify", json={"token": raw})


def test_login_merges_anon_chat_and_clears_cookie(client, db, mailer):
    anon, raw = create_anon(db, ip="1.2.3.4")
    chat = ChatSession(anon_id=anon.id, title="tamu")
    db.add(chat)
    db.commit()
    chat_id = chat.id

    r = _login_with_anon_cookie(client, db, mailer, "merge@example.com", raw)
    assert r.status_code == 200, r.text
    assert r.json()["merged"] is True

    # server sends a clearing directive for the anon cookie
    set_cookies = [h.lower() for h in r.headers.get_list("set-cookie")]
    assert any(h.startswith("gabriel_anon=") and "max-age=0" in h for h in set_cookies)

    user = db.scalar(select(User).where(User.email == "merge@example.com"))
    assert user is not None

    db.expire_all()
    chat = db.get(ChatSession, chat_id)
    assert chat.user_id == user.id
    assert chat.anon_id is None

    anon_row = db.get(AnonSession, anon.id)
    assert anon_row.merged_into_user_id == user.id
    assert anon_row.merged_at is not None

    # merged chat now visible to the logged-in user via /api/auth/me session
    assert client.get("/api/auth/me").json()["user"]["id"] == str(user.id)


def test_login_no_anon_cookie_merged_false(client, db, mailer):
    r = _login_with_anon_cookie(client, db, mailer, "plain@example.com", "does-not-exist")
    assert r.status_code == 200
    assert r.json()["merged"] is False


# --------------------------------------------------------------------------- #
# anon cookie validity: expired / merged
# --------------------------------------------------------------------------- #
def test_expired_anon_not_recognized(client, db):
    anon, raw = create_anon(db, ip="1.2.3.4")
    now = datetime.now(UTC)
    anon.created_at = now - timedelta(hours=2)
    anon.expires_at = now - timedelta(hours=1)
    db.commit()
    r = client.get("/api/auth/me", cookies={deps.COOKIE_ANON: raw})
    assert r.json()["anon"] is False
    assert r.json()["user"] is None


def test_anon_cookie_invalid_after_merge(client, db, services):
    anon, raw = create_anon(db, ip="1.2.3.4")
    other = User(email="other@example.com", locale="id")
    db.add(other)
    db.commit()
    deps.merge_anon_into_user(db, anon.id, other.id)
    req = _cookie_req(raw, services)
    # read path (get_principal) does not resurrect the merged anon
    principal = deps.get_principal(req, db)
    assert principal.is_user is False
    assert principal.is_anon is False
    r = client.get("/api/auth/me", cookies={deps.COOKIE_ANON: raw})
    assert r.json()["anon"] is False