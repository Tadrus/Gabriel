"""Auth tests: magic link, verify, Google OIDC, me, logout, locale.

Uses the TestClient cookie jar for session/anon/oauth cookies and monkeypatches
``app.auth.google.exchange_and_verify`` for the Google callback.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import AuthSession, LoginToken, User


def _token_from_email(mailer, index=-1):
    body = mailer.sent[index]["body"]
    m = re.search(r"token=([A-Za-z0-9_-]+)", body)
    assert m, f"no token in email body: {body!r}"
    return m.group(1)


def _request_magic(client, email):
    r = client.post("/api/auth/email", json={"email": email})
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True}


def _login(client, db, mailer, email="a@example.com"):
    """Full magic-link flow; returns the session token from the cookie jar."""
    _request_magic(client, email)
    raw = _token_from_email(mailer)
    r = client.post("/api/auth/verify", json={"token": raw})
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------- #
# magic link / email
# --------------------------------------------------------------------------- #
def test_email_link_sent_once_and_ok_for_unknown_email(client, mailer):
    _request_magic(client, "new@example.com")
    assert len(mailer.sent) == 1
    assert mailer.sent[0]["to"] == "new@example.com"
    assert "token=" in mailer.sent[0]["body"]


def test_email_malformed_format_422(client):
    r = client.post("/api/auth/email", json={"email": "not-an-email"})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"


def test_magic_verify_sets_session_and_creates_user(client, mailer, db):
    data = _login(client, db, mailer)
    assert data["ok"] is True
    assert data["merged"] is False
    assert data["user"]["email"] == "a@example.com"
    assert data["user"]["timezone"] == "Asia/Jakarta"
    user = db.scalar(select(User).where(User.email == "a@example.com"))
    assert user is not None and user.email_verified_at is not None
    # session row created
    assert db.query(AuthSession).count() == 1
    # session cookie present in jar
    assert "gabriel_session" in client.cookies


def test_magic_verify_reuse_401(client, mailer, db):
    _request_magic(client, "a@example.com")
    raw = _token_from_email(mailer)
    assert client.post("/api/auth/verify", json={"token": raw}).status_code == 200
    r = client.post("/api/auth/verify", json={"token": raw})
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


def test_expired_token_401(client, db, mailer):
    _request_magic(client, "a@example.com")
    raw = _token_from_email(mailer)
    token = db.query(LoginToken).one()
    now = datetime.now(UTC)
    token.created_at = now - timedelta(minutes=2)
    token.expires_at = now - timedelta(minutes=1)
    db.commit()
    r = client.post("/api/auth/verify", json={"token": raw})
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


def test_foreign_token_401(client):
    r = client.post("/api/auth/verify", json={"token": "not-a-real-token"})
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


def test_new_token_invalidates_old(client, mailer):
    _request_magic(client, "a@example.com")
    old = _token_from_email(mailer, index=-1)
    _request_magic(client, "a@example.com")
    new = _token_from_email(mailer, index=-1)
    assert client.post("/api/auth/verify", json={"token": old}).status_code == 401
    assert client.post("/api/auth/verify", json={"token": new}).status_code == 200


def test_email_rate_limit_6th_429(client, mailer):
    for _ in range(5):
        _request_magic(client, "rate@example.com")
    r = client.post("/api/auth/email", json={"email": "rate@example.com"})
    assert r.status_code == 429
    assert r.json()["code"] == "rate_limited"
    assert "reset_at" in r.json()


def test_email_locale_follows_user(client, mailer, db):
    from tests.helpers import create_user

    create_user(db, email="id@example.com", locale="id")
    create_user(db, email="en@example.com", locale="en")
    _request_magic(client, "en@example.com")
    assert mailer.sent[-1]["subject"] == "Your Gabriel sign-in link"
    _request_magic(client, "id@example.com")
    assert mailer.sent[-1]["subject"] == "Tautan masuk Gabriel"
    # unknown user -> default id
    _request_magic(client, "nobody@example.com")
    assert mailer.sent[-1]["subject"] == "Tautan masuk Gabriel"


# --------------------------------------------------------------------------- #
# me / patch me / logout
# --------------------------------------------------------------------------- #
def test_me_anonymous_and_stale_cookie(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json() == {"user": None, "anon": False, "anon_quota": None}
    # a cookie that matches no session yields no user
    client.cookies.set("gabriel_session", "bogus-token")
    r = client.get("/api/auth/me")
    assert r.json()["user"] is None


def test_me_logged_in(client, mailer, db):
    data = _login(client, db, mailer)
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    body = r.json()
    assert body["user"] == data["user"]
    assert body["anon"] is False
    assert body["anon_quota"] is None


def test_logout_revokes(client, mailer, db):
    _login(client, db, mailer)
    assert client.get("/api/auth/me").json()["user"] is not None
    r = client.post("/api/auth/logout")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    assert "gabriel_session" not in client.cookies
    assert db.query(AuthSession).one().revoked_at is not None
    assert client.get("/api/auth/me").json()["user"] is None


def test_patch_me_locale(client, mailer, db):
    _login(client, db, mailer)
    r = client.patch("/api/auth/me", json={"locale": "en"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "locale": "en"}
    assert client.get("/api/auth/me").json()["user"]["locale"] == "en"
    assert db.query(User).one().locale == "en"


def test_patch_me_requires_login(client):
    r = client.patch("/api/auth/me", json={"locale": "en"})
    assert r.status_code == 401
    assert r.json()["code"] == "login_required"


def test_patch_me_invalid_locale(client, mailer, db):
    _login(client, db, mailer)
    r = client.patch("/api/auth/me", json={"locale": "xx"})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"


# --------------------------------------------------------------------------- #
# Google
# --------------------------------------------------------------------------- #
def _google_state(client):
    r = client.get("/api/auth/google/start", follow_redirects=False)
    assert r.status_code == 302
    assert "accounts.google.com" in r.headers["location"]
    assert "gabriel_oauth_state" in client.cookies
    m = re.search(r"[?&]state=([^&]+)", r.headers["location"])
    assert m
    return m.group(1)


def test_google_email_not_verified_403(client, monkeypatch):
    from app.auth import google as google_auth

    monkeypatch.setattr(
        google_auth,
        "exchange_and_verify",
        lambda settings, code, verifier: {
            "sub": "sub-1", "email": "a@example.com", "email_verified": False,
        },
    )
    state = _google_state(client)
    r = client.get(f"/api/auth/google/callback?state={state}&code=xyz")
    assert r.status_code == 403
    assert r.json()["code"] == "email_not_verified"
    # no session should have been created
    assert "gabriel_session" not in client.cookies


def test_google_bad_state_401(client, monkeypatch):
    from app.auth import google as google_auth

    monkeypatch.setattr(
        google_auth,
        "exchange_and_verify",
        lambda settings, code, verifier: {
            "sub": "sub-1", "email": "a@example.com", "email_verified": True,
        },
    )
    r = client.get("/api/auth/google/callback?state=wrong&code=xyz")
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


def test_google_links_to_existing_email_user(client, monkeypatch, db):
    from sqlalchemy import select

    from app.auth import google as google_auth
    from tests.helpers import create_user

    existing = create_user(db, email="a@example.com", locale="id")
    monkeypatch.setattr(
        google_auth,
        "exchange_and_verify",
        lambda settings, code, verifier: {
            "sub": "google-sub-42", "email": "a@example.com", "email_verified": True,
        },
    )
    state = _google_state(client)
    r = client.get(f"/api/auth/google/callback?state={state}&code=xyz",
                   follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"].endswith("/app/chat")
    assert "gabriel_session" in client.cookies
    # same user, google_sub linked (refresh: request used a different session)
    db.expire_all()
    user = db.scalar(select(User).where(User.email == "a@example.com"))
    assert user.id == existing.id
    assert user.google_sub == "google-sub-42"
    assert client.get("/api/auth/me").json()["user"]["id"] == str(existing.id)


def test_google_creates_new_user(client, monkeypatch, db):
    from sqlalchemy import select

    from app.auth import google as google_auth

    monkeypatch.setattr(
        google_auth,
        "exchange_and_verify",
        lambda settings, code, verifier: {
            "sub": "brand-new", "email": "fresh@example.com", "email_verified": True,
        },
    )
    state = _google_state(client)
    r = client.get(f"/api/auth/google/callback?state={state}&code=xyz",
                   follow_redirects=False)
    assert r.status_code == 302
    user = db.scalar(select(User).where(User.google_sub == "brand-new"))
    assert user is not None
    assert user.email == "fresh@example.com"


def test_google_sub_takes_precedence(client, monkeypatch, db):
    """A google_sub match wins over an email match (same address, sub differs)."""
    from sqlalchemy import select

    from app.auth import google as google_auth
    from tests.helpers import create_user

    first = create_user(db, email="a@example.com", locale="id")
    first.google_sub = "existing-sub"
    db.commit()
    monkeypatch.setattr(
        google_auth,
        "exchange_and_verify",
        lambda settings, code, verifier: {
            "sub": "existing-sub", "email": "a@example.com", "email_verified": True,
        },
    )
    state = _google_state(client)
    r = client.get(f"/api/auth/google/callback?state={state}&code=xyz",
                   follow_redirects=False)
    assert r.status_code == 302
    assert db.scalar(select(User).where(User.email == "a@example.com")).id == first.id
    assert db.query(User).count() == 1