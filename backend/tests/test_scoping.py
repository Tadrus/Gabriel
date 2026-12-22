"""Cross-user isolation: no owner ever sees another user's data."""
from __future__ import annotations

from datetime import date

from app.agent.llm import ToolCall
from app.models import ChatSession, Evaluation, Message
from tests.helpers import auth_cookies, create_session_token, create_user, fake_result


def _steps(events):
    return [e["step"] for e in events if e.get("type") == "step"]


def _setup(client, db, on):
    a = create_user(db, email="a@example.com")
    a_cookies = auth_cookies(create_session_token(db, a))
    sa = ChatSession(user_id=a.id, title="Sesi A")
    db.add(sa)
    db.flush()
    db.add(Message(session_id=sa.id, role="user", content="rahasia A"))
    ev = Evaluation(user_id=a.id, eval_date=date(2026, 12, 22), kind="harian",
                    title="Evaluasi A", content="isi rahasia A", created_via="page",
                    on_source_id="source:aeval")
    db.add(ev)
    db.commit()
    on.sources["source:aeval"] = {
        "title": "Evaluasi A", "content": "sabar dalam evaluasi A",
        "embedded": True, "notebook_id": "nb",
    }
    b = create_user(db, email="b@example.com")
    b_cookies = auth_cookies(create_session_token(db, b))
    return a, a_cookies, sa, ev, b, b_cookies


def test_user_b_cannot_access_user_a_session(client, db, on):
    a, a_cookies, sa, ev, b, b_cookies = _setup(client, db, on)
    for method in ("get", "patch", "delete"):
        kwargs = {"cookies": b_cookies}
        if method == "patch":
            kwargs["json"] = {"title": "X"}
        r = getattr(client, method)(f"/api/sessions/{sa.id}", **kwargs)
        assert r.status_code == 404, (method, r.text)
        assert r.json()["code"] == "not_found"


def test_user_b_cannot_access_user_a_evaluation(client, db, on):
    a, a_cookies, sa, ev, b, b_cookies = _setup(client, db, on)
    for method in ("get", "patch", "delete"):
        kwargs = {"cookies": b_cookies}
        if method == "patch":
            kwargs["json"] = {"title": "X"}
        r = getattr(client, method)(f"/api/evaluations/{ev.id}", **kwargs)
        assert r.status_code == 404, (method, r.text)
        assert r.json()["code"] == "not_found"


def test_read_session_tool_other_user_not_found(client, db, on, llm):
    a, a_cookies, sa, ev, b, b_cookies = _setup(client, db, on)
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "read_session", {"session_id": str(sa.id)})]),
        fake_result(content="tidak bisa"),
    ]
    r = client.post("/api/chat", json={"message": "baca sesi A"}, cookies=b_cookies)
    assert r.status_code == 200, r.text
    read = [s for s in _steps(_parse(r.text)) if s["tool"] == "read_session"]
    assert read and read[0]["summary"] == "Sesi tidak ditemukan"


def test_search_evaluasi_never_leaks_user_a_sources(client, db, on, llm):
    a, a_cookies, sa, ev, b, b_cookies = _setup(client, db, on)
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "search_evaluasi", {"query": "sabar"})]),
        fake_result(content="tidak ada evaluasi"),
    ]
    r = client.post("/api/chat", json={"message": "cari evaluasiku"}, cookies=b_cookies)
    assert r.status_code == 200, r.text
    steps = _steps(_parse(r.text))
    se = [s for s in steps if s["tool"] == "search_evaluasi"]
    assert se and "0 hasil" in se[0]["summary"]


def test_sources_route_rejects_non_allowlist(client, db, on):
    on.sources["source:kitab1"] = {
        "title": "Al-Qur'an", "content": "isi", "embedded": True, "notebook_id": "nb",
    }
    a = create_user(db)
    cookies = auth_cookies(create_session_token(db, a))
    assert client.get("/api/sources/source:outside", cookies=cookies).status_code == 404
    ok = client.get("/api/sources/source:kitab1", cookies=cookies)
    assert ok.status_code == 200
    assert ok.json()["source_id"] == "source:kitab1"


def test_anon_cannot_read_user_session(client, db, on):
    a, a_cookies, sa, ev, b, b_cookies = _setup(client, db, on)
    from tests.helpers import create_anon
    anon, raw = create_anon(db, ip="9.9.9.9")
    r = client.get(f"/api/sessions/{sa.id}", cookies={"gabriel_anon": raw})
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


def _parse(text):
    import json
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events