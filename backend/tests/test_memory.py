"""Memory tests: GET shape, budget, patch/remove, revisions, PUT reset, anon 401.

Exercises both the HTTP routes and the ``apply_memory_op``/``clear_memory``
store helpers in ``app.memory.routes``.
"""
from __future__ import annotations

from sqlalchemy import select

from app.memory.routes import apply_memory_op, clear_memory, get_memory
from app.models import Memory, MemoryRevision
from tests.helpers import auth_cookies, create_session_token, create_user


def _empty_state() -> dict:
    return {
        "user": {"content": "", "used": 0, "limit": 1500},
        "notes": {"content": "", "used": 0, "limit": 2000},
    }


def _login(client, db):
    user = create_user(db, email="mem@example.com")
    token = create_session_token(db, user)
    return user, auth_cookies(token)


def test_get_shape(client, db):
    _, cookies = _login(client, db)
    r = client.get("/api/memory", cookies=cookies)
    assert r.status_code == 200
    assert r.json() == _empty_state()


def test_anon_401(client):
    r = client.get("/api/memory")
    assert r.status_code == 401
    assert r.json()["code"] == "login_required"
    r = client.put("/api/memory")
    assert r.status_code == 401


def test_budget_reject(db):
    user, _ = _login_ctx(db)
    result = apply_memory_op(db, user.id, "user", "add", content="x" * 1501)
    assert result["ok"] is False
    assert result["error"] == "budget_exceeded"
    assert result["limit"] == 1500
    # unchanged
    assert get_memory(db, user.id)["user"]["content"] == ""


def test_patch_and_remove(db):
    user, _ = _login_ctx(db)
    apply_memory_op(db, user.id, "user", "add", content="nama saya A")
    apply_memory_op(db, user.id, "user", "add", content="senang belajar")
    state = get_memory(db, user.id)
    assert state["user"]["content"] == "nama saya A\nsenang belajar"

    # patch replaces a substring
    apply_memory_op(db, user.id, "user", "patch",
                    old_text="senang belajar", content="suka baca kitab")
    assert get_memory(db, user.id)["user"]["content"] == "nama saya A\nsuka baca kitab"

    # remove deletes a substring
    apply_memory_op(db, user.id, "user", "remove", old_text="\nsuka baca kitab")
    assert get_memory(db, user.id)["user"]["content"] == "nama saya A"

    # missing old_text -> not_found
    result = apply_memory_op(db, user.id, "user", "patch",
                             old_text="nope", content="x")
    assert result == {"ok": False, "error": "not_found"}


def test_revisions_recorded(db):
    user, _ = _login_ctx(db)
    apply_memory_op(db, user.id, "notes", "add", content="revisi satu")
    apply_memory_op(db, user.id, "notes", "add", content="revisi dua")
    revisions = db.scalars(
        select(MemoryRevision).where(MemoryRevision.user_id == user.id)
    ).all()
    # first add had empty old content (not recorded), second recorded "revisi satu"
    assert [r.content for r in revisions] == ["revisi satu"]


def test_put_resets_and_records_revision(client, db):
    user, cookies = _login(client, db)
    client.post("/api/memory", cookies=cookies)  # no-op
    apply_memory_op(db, user.id, "notes", "add", content="akan terhapus")
    r = client.put("/api/memory", cookies=cookies)
    assert r.status_code == 200
    assert r.json() == _empty_state()
    revisions = db.scalars(
        select(MemoryRevision).where(MemoryRevision.user_id == user.id)
    ).all()
    assert [rev.content for rev in revisions] == ["akan terhapus"]


def test_clear_memory_idempotent(db):
    user, _ = _login_ctx(db)
    clear_memory(db, user.id)  # nothing yet, must not error
    assert get_memory(db, user.id) == _empty_state()


def _login_ctx(db):
    user = create_user(db, email="ctx@example.com")
    return user, None