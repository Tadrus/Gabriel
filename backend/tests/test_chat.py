"""Chat SSE endpoint tests: agent turn, citations, quota, attachments, tools."""
from __future__ import annotations

import base64
import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.agent.llm import LLMError, ToolCall
from app.config import MAX_MESSAGE_CHARS
from app.errors import ApiError
from app.models import ChatAttachment, ChatSession, Evaluation, Message, UsageEvent
from tests.helpers import auth_cookies, create_session_token, create_user, fake_result

KITAB_CONTENT = (
    "S:2:153 — Sabarlah dan tolonglah diri kalian dengan sabar dan salat. "
    "Sesungguhnya Allah bersama orang-orang yang sabar dan tabah dalam "
    "menghadapi cobaan hidup. Ini adalah petunjuk bagi siapa saja yang memohon."
)

FINAL_ANSWER = (
    "Apa dalil tentang sabar?\n"
    "[[1]] Sabarlah dan tolonglah diri kalian dengan sabar dan salat.\n\n"
    '```json\n{"citations":[{"n":1,"source_id":"source:kitab1",'
    '"kitab":"Al-Qur\'an","ref":"2:153","quote":"Sabarlah dan tolonglah '
    'diri kalian dengan sabar dan salat."}]}\n```'
)

FABRICATED_ANSWER = (
    "Jawaban yang tidak mengutip sumber sama sekali.\n\n"
    '```json\n{"citations":[{"n":1,"source_id":"source:kitab1",'
    '"quote":"Kata kata yang tidak ada dalam sumber kitab mana pun sama sekali"}]}\n```'
)

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
_DOC = "Dokumen contoh berisi teks tentang kesabaran dalam kehidupan sehari-hari."


def _seed_kitab(on):
    on.sources["source:kitab1"] = {
        "title": "Al-Qur'an",
        "content": KITAB_CONTENT,
        "embedded": True,
        "notebook_id": "nb",
    }


def _parse_sse(text):
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


def _user(client, db):
    user = create_user(db)
    token = create_session_token(db, user)
    return user, auth_cookies(token)


def _steps(events):
    return [e["step"] for e in events if e.get("type") == "step"]


# --------------------------------------------------------------------------- #
# full turn
# --------------------------------------------------------------------------- #
def test_full_turn_sse_events_and_saved_message(client, db, on, llm):
    _seed_kitab(on)
    user, cookies = _user(client, db)
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "search_kitab", {"query": "sabar"})]),
        fake_result(content=FINAL_ANSWER),
    ]

    r = client.post("/api/chat", json={"message": "Apa dalil tentang sabar?"}, cookies=cookies)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse(r.text)
    types = [e["type"] for e in events]
    assert types[0] == "step"
    assert types[-1] == "done"
    assert "delta" in types
    assert "citation" in types

    citations = [e["citation"] for e in events if e.get("type") == "citation"]
    assert len(citations) == 1
    assert citations[0]["source_id"] == "source:kitab1"
    assert citations[0]["verified"] is True

    steps = _steps(events)
    summaries = [s["summary"] for s in steps]
    assert any(s == "Menyusun jawaban" for s in summaries)
    assert any("1 dari 1 rujukan terverifikasi" in s for s in summaries)
    assert steps[0]["tool"] == "search_kitab"

    done = next(e for e in events if e["type"] == "done")
    session_id = done["session_id"]
    message_id = done["message_id"]

    session = db.get(ChatSession, session_id)
    assert session is not None
    assert session.title == "Apa dalil tentang sabar?"

    assistant = db.get(Message, message_id)
    assert assistant.role == "assistant"
    assert "[[1]]" in assistant.content
    assert len(assistant.citations) == 1
    assert assistant.citations[0]["source_id"] == "source:kitab1"
    assert assistant.citations[0]["verified"] is True
    assert isinstance(assistant.trace, list) and assistant.trace
    assert assistant.model == "fake-model"


def test_second_message_in_session_uses_history(client, db, llm):
    user, cookies = _user(client, db)
    llm.scripted = [fake_result(content="Jawaban pertama.")]
    r1 = client.post("/api/chat", json={"message": "Halo apa kabar"}, cookies=cookies)
    events = _parse_sse(r1.text)
    done = next(e for e in events if e["type"] == "done")
    session_id = done["session_id"]

    llm.scripted = [fake_result(content="Jawaban kedua.")]
    r2 = client.post(
        "/api/chat", json={"session_id": session_id, "message": "Lanjutkan"},
        cookies=cookies,
    )
    assert r2.status_code == 200, r2.text
    assert any(
        m.get("role") == "user" and "Halo apa kabar" in m.get("content", "")
        for m in llm.calls[-1]["messages"]
    )


def test_new_session_created_when_no_session_id(client, db, llm):
    user, cookies = _user(client, db)
    llm.scripted = [fake_result(content="ok.")]
    client.post("/api/chat", json={"message": "Membuat sesi baru"}, cookies=cookies)
    session = db.scalar(select(ChatSession).where(ChatSession.user_id == user.id))
    assert session.title == "Membuat sesi baru"


# --------------------------------------------------------------------------- #
# citation failure / error paths
# --------------------------------------------------------------------------- #
def test_no_valid_citations_regenerate_then_no_reference(client, db, on, llm):
    _seed_kitab(on)
    user, cookies = _user(client, db)
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "search_kitab", {"query": "sabar"})]),
        fake_result(content=FABRICATED_ANSWER),
        fake_result(content=FABRICATED_ANSWER),
    ]
    r = client.post("/api/chat", json={"message": "Dalil sabar"}, cookies=cookies)
    assert r.status_code == 200, r.text
    events = _parse_sse(r.text)
    assert any(e.get("type") == "error" and e.get("code") == "no_reference" for e in events)
    # only the user message is saved, no assistant message
    msgs = db.scalars(select(Message)).all()
    assert len(msgs) == 1
    assert msgs[0].role == "user"


def test_llm_error_yields_model_error(client, db, llm):
    user, cookies = _user(client, db)

    def _boom(*args, **kwargs):
        raise LLMError("boom")

    llm.scripted = [_boom]
    r = client.post("/api/chat", json={"message": "Pancing error"}, cookies=cookies)
    assert r.status_code == 200, r.text
    events = _parse_sse(r.text)
    assert events == [{"type": "error", "code": "model_error"}]
    # the user message is persisted before streaming, but no assistant message
    msgs = db.scalars(select(Message)).all()
    assert len(msgs) == 1
    assert msgs[0].role == "user"


# --------------------------------------------------------------------------- #
# quota + validation
# --------------------------------------------------------------------------- #
def test_quota_exhausted_429_before_stream(client, db):
    user, cookies = _user(client, db)
    db.add(UsageEvent(user_id=user.id, model="m", kind="chat",
                      cost_usd=Decimal("0.02027"), status="settled"))
    db.commit()
    r = client.post("/api/chat", json={"message": "halo"}, cookies=cookies)
    assert r.status_code == 429
    body = r.json()
    assert body["code"] == "quota_exhausted"
    assert body["window"] in ("daily", "weekly")
    assert "reset_at" in body


def test_too_long_message_422(client, db):
    user, cookies = _user(client, db)
    r = client.post(
        "/api/chat", json={"message": "x" * (MAX_MESSAGE_CHARS + 1)}, cookies=cookies
    )
    assert r.status_code == 422
    assert r.json()["code"] == "too_long"


def test_chat_rate_limit_30_per_hour(client, db, llm):
    user, cookies = _user(client, db)
    session = ChatSession(user_id=user.id, title="x")
    db.add(session)
    db.flush()
    for _ in range(30):
        db.add(Message(session_id=session.id, role="user", content="m"))
    db.commit()
    r = client.post("/api/chat", json={"message": "halo"}, cookies=cookies)
    assert r.status_code == 429
    assert r.json()["code"] == "rate_limited"
    assert "reset_at" in r.json()
    assert not llm.calls


# --------------------------------------------------------------------------- #
# attachments
# --------------------------------------------------------------------------- #
def test_attachment_image_stored_and_vision_model(client, db, services, llm):
    user, cookies = _user(client, db)
    llm.scripted = [fake_result(content="Saya melihat gambar.")]
    r = client.post(
        "/api/chat",
        json={
            "message": "Apa isi gambar ini",
            "images": [{
                "filename": "a.png", "mime": "image/png",
                "data_base64": base64.b64encode(_PNG).decode(),
            }],
        },
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    # the image triggers the vision model (loop selects vision when images present)
    assert llm.calls[-1]["model"] == services.settings.llm_vision_model

    attachment = db.scalar(select(ChatAttachment).where(ChatAttachment.kind == "image"))
    assert attachment is not None
    assert attachment.mime == "image/png"
    path = Path(services.settings.uploads_dir) / attachment.storage_path
    assert path.is_file()
    assert path.read_bytes() == _PNG

    # served back through the authenticated endpoint
    resp = client.get(f"/api/attachments/{attachment.id}", cookies=cookies)
    assert resp.status_code == 200
    assert resp.content == _PNG


def test_attachment_document_text_reaches_prompt(client, db, services, llm):
    user, cookies = _user(client, db)
    llm.scripted = [fake_result(content="Saya sudah membaca dokumen.")]
    r = client.post(
        "/api/chat",
        json={
            "message": "Baca dokumen ini",
            "document": {
                "filename": "a.txt", "mime": "text/plain",
                "data_base64": base64.b64encode(_DOC.encode()).decode(),
            },
        },
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    last_content = llm.calls[-1]["messages"][-1]["content"]
    assert "<data>" in last_content
    assert _DOC in last_content

    attachment = db.scalar(select(ChatAttachment).where(ChatAttachment.kind == "document"))
    assert attachment is not None
    assert attachment.extracted_text == _DOC


# --------------------------------------------------------------------------- #
# tools
# --------------------------------------------------------------------------- #
def test_save_evaluation_tool_creates_with_agent_via(client, db, llm):
    user, cookies = _user(client, db)
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "save_evaluation", {
            "title": "Evaluasi", "content": "Isi evaluasi", "eval_date": "2026-12-22",
        })]),
        fake_result(content="Evaluasi tersimpan."),
    ]
    r = client.post("/api/chat", json={"message": "simpan evaluasiku"}, cookies=cookies)
    assert r.status_code == 200, r.text
    events = _parse_sse(r.text)
    assert next(e for e in events if e["type"] == "done")
    ev = db.scalar(select(Evaluation).where(Evaluation.user_id == user.id))
    assert ev is not None
    assert ev.created_via == "agent"
    assert ev.content == "Isi evaluasi"


def test_save_evaluation_requires_confirmation_when_exists(client, db, llm):
    user, cookies = _user(client, db)
    from datetime import date
    db.add(Evaluation(user_id=user.id, eval_date=date(2026, 12, 22), kind="harian",
                      title="Lama", content="Konten lama", created_via="page"))
    db.commit()
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "save_evaluation", {
            "title": "Baru", "content": "Konten baru", "eval_date": "2026-12-22",
        })]),
        fake_result(content="Butuh konfirmasi."),
    ]
    r = client.post("/api/chat", json={"message": "timpa evaluasi"}, cookies=cookies)
    assert r.status_code == 200, r.text
    # unchanged: only one evaluation, still the old content
    rows = db.scalars(select(Evaluation).where(Evaluation.user_id == user.id)).all()
    assert len(rows) == 1
    assert rows[0].content == "Konten lama"


def test_tools_read_and_list_sessions_across_sessions(client, db, llm):
    user, cookies = _user(client, db)
    s1 = ChatSession(user_id=user.id, title="Sesi satu")
    db.add(s1)
    db.flush()
    db.add(Message(session_id=s1.id, role="user", content="Pertanyaan lama"))
    db.commit()
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "list_sessions", {"limit": 10})]),
        fake_result(tool_calls=[ToolCall("t2", "read_session", {"session_id": str(s1.id)})]),
        fake_result(content="Saya membuka sesi lain."),
    ]
    r = client.post("/api/chat", json={"message": "buka sesi lain"}, cookies=cookies)
    assert r.status_code == 200, r.text
    events = _parse_sse(r.text)
    steps = _steps(events)
    tools = [s["tool"] for s in steps]
    assert "list_sessions" in tools
    assert "read_session" in tools
    assert next(e for e in events if e["type"] == "done")


def test_read_session_other_user_not_found(client, db, llm):
    user, cookies = _user(client, db)
    s1 = ChatSession(user_id=user.id, title="Sesi A")
    db.add(s1)
    db.flush()
    db.add(Message(session_id=s1.id, role="user", content="rahasia"))
    db.commit()

    b = create_user(db, email="b@example.com")
    b_cookies = auth_cookies(create_session_token(db, b))
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "read_session", {"session_id": str(s1.id)})]),
        fake_result(content="Tidak bisa."),
    ]
    r = client.post("/api/chat", json={"message": "baca sesi A"}, cookies=b_cookies)
    assert r.status_code == 200, r.text
    steps = _steps(_parse_sse(r.text))
    read = [s for s in steps if s["tool"] == "read_session"]
    assert read and read[0]["summary"] == "Sesi tidak ditemukan"


# --------------------------------------------------------------------------- #
# vision images reach the model as multimodal content parts
# --------------------------------------------------------------------------- #
def test_vision_image_sent_as_multimodal_content_parts(client, db, services, llm):
    user, cookies = _user(client, db)
    llm.scripted = [fake_result(content="Saya melihat gambar.")]
    r = client.post(
        "/api/chat",
        json={
            "message": "Apa isi gambar ini",
            "images": [{
                "filename": "a.png", "mime": "image/png",
                "data_base64": base64.b64encode(_PNG).decode(),
            }],
        },
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    call = llm.calls[-1]
    # vision model is selected
    assert call["model"] == services.settings.llm_vision_model
    # the final user message carries the images as content parts
    last = call["messages"][-1]
    assert last["role"] == "user"
    assert isinstance(last["content"], list)
    kinds = [p["type"] for p in last["content"]]
    assert kinds[0] == "text"
    assert last["content"][0]["text"] == "Apa isi gambar ini"
    assert "image_url" in kinds
    img = next(p for p in last["content"] if p["type"] == "image_url")
    assert img["image_url"]["url"] == (
        "data:image/png;base64," + base64.b64encode(_PNG).decode()
    )


# --------------------------------------------------------------------------- #
# a quota error inside a tool ends the SSE with an error event, no crash
# --------------------------------------------------------------------------- #
def test_tool_quota_error_yields_sse_error_not_crash(client, db, llm, monkeypatch):
    import app.quota as quota_mod

    user, cookies = _user(client, db)
    llm.scripted = [
        fake_result(tool_calls=[ToolCall("t1", "search_kitab", {"query": "sabar"})]),
    ]

    def _charge_fail(*args, **kwargs):
        raise ApiError(
            "quota_exhausted", 429, window="weekly",
            reset_at="2026-12-28T00:00:00+07:00", login_required=True,
        )

    monkeypatch.setattr(quota_mod, "charge", _charge_fail)
    r = client.post("/api/chat", json={"message": "Apa dalil sabar?"}, cookies=cookies)
    assert r.status_code == 200, r.text
    events = _parse_sse(r.text)
    assert events[-1]["type"] == "error"
    err = events[-1]
    assert err["code"] == "quota_exhausted"
    assert err["window"] == "weekly"
    assert err["reset_at"] == "2026-12-28T00:00:00+07:00"
    assert err["login_required"] is True
    # the user message is persisted, but no assistant message is saved
    msgs = db.scalars(select(Message)).all()
    assert [m.role for m in msgs] == ["user"]


# --------------------------------------------------------------------------- #
# condense trigger prefers provider-reported input_tokens
# --------------------------------------------------------------------------- #
def test_condense_triggered_by_provider_input_tokens(client, db, services, llm):
    user, cookies = _user(client, db)
    # lower thresholds so a modest provider-reported count triggers condense
    services.settings.condense_trigger_tokens = 1000
    services.settings.condense_tail_tokens = 10
    # history whose LOCAL estimate is well under the trigger, but whose newest
    # assistant message reports a large provider input_tokens
    s = ChatSession(user_id=user.id, title="Panjang")
    db.add(s)
    db.flush()
    db.add(Message(session_id=s.id, role="user", content="Pertanyaan awal " + "berulang " * 50))
    db.add(Message(
        session_id=s.id, role="assistant", content="Jawaban " * 50,
        input_tokens=50000, output_tokens=100,
    ))
    db.commit()

    llm.scripted = [
        fake_result(content="RINGKASAN-KONDENSASI"),
        fake_result(content="Jawaban baru."),
    ]
    r = client.post("/api/chat", json={"session_id": str(s.id), "message": "halo"}, cookies=cookies)
    assert r.status_code == 200, r.text
    events = _parse_sse(r.text)
    assert next(e for e in events if e["type"] == "done")
    # the first scripted call was the condense summary: it ran even though the
    # local token estimate is far below the trigger, proving the provider value
    # drove the decision
    db.refresh(s)
    assert s.summary == "RINGKASAN-KONDENSASI"