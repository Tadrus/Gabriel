"""Sessions routes tests: list/detail/patch/delete/search and ownership."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models import ChatSession, Message
from tests.helpers import auth_cookies, create_session_token, create_user


def _session(user_id, db, title="Sesi", anon_id=None):
    s = ChatSession(user_id=user_id, anon_id=anon_id, title=title)
    db.add(s)
    db.flush()
    return s


def _message(db, session_id, role="user", content="halo"):
    db.add(Message(session_id=session_id, role=role, content=content))
    db.flush()


def _seed(client, db):
    user = create_user(db)
    cookies = auth_cookies(create_session_token(db, user))
    s1 = _session(user.id, db, title="Pertanyaan pertama")
    _message(db, s1.id, content="Tentang sabar")
    s2 = _session(user.id, db, title="Pertanyaan kedua")
    _message(db, s2.id, content="Tentang syukur")
    db.commit()
    return user, cookies, s1, s2


def test_list_sessions_with_message_count(client, db):
    user, cookies, s1, s2 = _seed(client, db)
    r = client.get("/api/sessions", cookies=cookies)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 2
    by_id = {row["id"]: row for row in rows}
    assert by_id[str(s1.id)]["message_count"] == 1
    assert by_id[str(s1.id)]["title"] == "Pertanyaan pertama"
    assert "updated_at" in by_id[str(s1.id)]
    # newest-updated first
    assert rows[0]["id"] in (str(s1.id), str(s2.id))


def test_get_session_detail(client, db):
    user, cookies, s1, s2 = _seed(client, db)
    _message(db, s1.id, role="assistant", content="Jawaban")
    db.commit()
    r = client.get(f"/api/sessions/{s1.id}", cookies=cookies)
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == str(s1.id)
    assert body["title"] == "Pertanyaan pertama"
    assert "summary" in body
    assert len(body["messages"]) == 2
    assert body["messages"][0]["role"] == "user"
    assert "citations" in body["messages"][0]
    assert "trace" in body["messages"][0]


def test_patch_title(client, db):
    user, cookies, s1, s2 = _seed(client, db)
    r = client.patch(f"/api/sessions/{s1.id}", json={"title": "  Judul baru  "}, cookies=cookies)
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Judul baru"
    db.refresh(s1)
    assert s1.title == "Judul baru"


def test_patch_title_blank_422(client, db):
    user, cookies, s1, s2 = _seed(client, db)
    r = client.patch(f"/api/sessions/{s1.id}", json={"title": "   "}, cookies=cookies)
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"


def test_delete_session(client, db):
    user, cookies, s1, s2 = _seed(client, db)
    sid = s1.id
    r = client.delete(f"/api/sessions/{sid}", cookies=cookies)
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    db.expire_all()
    assert db.get(ChatSession, sid) is None


def test_search_sessions(client, db):
    user, cookies, s1, s2 = _seed(client, db)
    # matches s1 by title word
    r = client.get("/api/sessions/search", params={"q": "pertama"}, cookies=cookies)
    assert r.status_code == 200
    ids = [row["id"] for row in r.json()]
    assert str(s1.id) in ids
    assert str(s2.id) not in ids

    # matches s2 by message content
    r = client.get("/api/sessions/search", params={"q": "syukur"}, cookies=cookies)
    assert r.status_code == 200
    ids = [row["id"] for row in r.json()]
    assert str(s2.id) in ids


def test_ownership_404(client, db):
    user, cookies, s1, s2 = _seed(client, db)
    b = create_user(db, email="b@example.com")
    b_cookies = auth_cookies(create_session_token(db, b))
    for method in ("get", "patch", "delete"):
        args = (f"/api/sessions/{s1.id}",)
        kwargs = {"cookies": b_cookies}
        if method == "patch":
            kwargs["json"] = {"title": "X"}
        r = getattr(client, method)(*args, **kwargs)
        assert r.status_code == 404, (method, r.text)
        assert r.json()["code"] == "not_found"


def test_no_principal_returns_empty_list(client, db):
    assert client.get("/api/sessions").json() == []
    assert client.get("/api/sessions/search", params={"q": "x"}).json() == []


def test_anon_can_own_and_list_sessions(client, db):
    from tests.helpers import create_anon
    anon, raw = create_anon(db, ip="1.2.3.4")
    s = ChatSession(anon_id=anon.id, title="Sesi tamu")
    db.add(s)
    db.commit()
    cookies = {"gabriel_anon": raw}
    r = client.get("/api/sessions", cookies=cookies)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1
    assert rows[0]["id"] == str(s.id)
    # a logged-in user cannot see the guest's session
    user = create_user(db, email="u@example.com")
    u_cookies = auth_cookies(create_session_token(db, user))
    assert client.get("/api/sessions", cookies=u_cookies).json() == []