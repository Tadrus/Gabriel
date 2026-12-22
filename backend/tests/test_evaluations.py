"""evaluations CRUD + upload/extract + vision transcription (contract §11/17)."""
from __future__ import annotations

import io
from types import SimpleNamespace

from app.models import Evaluation, Job, UsageEvent
from tests.helpers import auth_cookies, create_session_token, create_user


def _user_cookies(client, db, email="a@example.com"):
    user = create_user(db, email=email)
    token = create_session_token(db, user)
    return user, auth_cookies(token)


def test_create_sets_kind_and_trims(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "  Judul saya  ", "content": "  Isi evaluasi  "},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["replaced"] is False
    assert body["kind"] == "harian"  # 2026-12-22 is Tuesday
    assert body["embed_status"] == "pending"
    ev = db.get(Evaluation, body["id"])
    assert ev.title == "Judul saya"
    assert ev.content == "Isi evaluasi"
    assert ev.created_via == "page"
    # a fresh ingest job was enqueued
    job = db.query(Job).filter(Job.kind == "ingest_evaluation").one()
    assert job.payload["evaluation_id"] == body["id"]


def test_default_date_is_today(client, db):
    from app.calendar_rules import today_wib

    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations", json={"title": "Hari ini", "content": "Isi"}, cookies=cookies
    )
    assert r.status_code == 200, r.text
    ev = db.query(Evaluation).one()
    assert ev.eval_date == today_wib()


def test_upsert_same_date_replaced(client, db):
    _, cookies = _user_cookies(client, db)
    r1 = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "A", "content": "isi satu"},
        cookies=cookies,
    )
    r2 = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "B", "content": "isi dua"},
        cookies=cookies,
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r2.json()["replaced"] is True
    assert db.query(Evaluation).count() == 1
    ev = db.query(Evaluation).one()
    assert ev.title == "B"
    assert ev.content == "isi dua"


def test_future_date_invalid(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2030-01-01", "title": "A", "content": "isi"},
        cookies=cookies,
    )
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_date"


def test_too_long_content(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "A", "content": "x" * 60001},
        cookies=cookies,
    )
    assert r.status_code == 422
    assert r.json()["code"] == "too_long"


def test_empty_content_invalid(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "A", "content": "   "},
        cookies=cookies,
    )
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"


def test_list_detail_patch_delete(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "Senin", "content": "isi senin"},
        cookies=cookies,
    )
    id1 = r.json()["id"]
    client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-20", "title": "Minggu", "content": "isi minggu"},
        cookies=cookies,
    )
    # list ordered eval_date desc
    r = client.get("/api/evaluations", cookies=cookies)
    assert r.status_code == 200
    rows = r.json()
    assert [row["eval_date"] for row in rows] == ["2026-12-22", "2026-12-20"]
    for row in rows:
        assert set(row) >= {"id", "eval_date", "kind", "title", "embed_status", "created_via"}
    # filter by kind
    r = client.get("/api/evaluations?kind=mingguan", cookies=cookies)
    assert [row["eval_date"] for row in r.json()] == ["2026-12-20"]
    # detail
    r = client.get(f"/api/evaluations/{id1}", cookies=cookies)
    assert r.status_code == 200
    body = r.json()
    assert body["content"] == "isi senin"
    assert body["id"] == id1
    # patch title + content
    r = client.patch(
        f"/api/evaluations/{id1}",
        json={"title": "Diubah", "content": "konten baru"},
        cookies=cookies,
    )
    assert r.status_code == 200
    ev = db.get(Evaluation, id1)
    assert ev.title == "Diubah"
    assert ev.content == "konten baru"
    # delete
    r = client.delete(f"/api/evaluations/{id1}", cookies=cookies)
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    r = client.get(f"/api/evaluations/{id1}", cookies=cookies)
    assert r.status_code == 404


def test_patch_content_resets_embed_and_enqueues_reindex(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "A", "content": "isi"},
        cookies=cookies,
    )
    eid = r.json()["id"]
    ev = db.get(Evaluation, eid)
    ev.embed_status = "embedded"
    ev.on_source_id = "source:abc"
    db.commit()
    r = client.patch(f"/api/evaluations/{eid}", json={"content": "konten diubah"}, cookies=cookies)
    assert r.status_code == 200, r.text
    db.expire_all()  # route committed in its own session; reload from DB
    ev = db.get(Evaluation, eid)
    assert ev.embed_status == "pending"
    assert ev.embed_error is None
    assert ev.embed_after is None
    reindex = db.query(Job).filter(Job.kind == "reindex_evaluation").one()
    assert reindex.payload["evaluation_id"] == eid


def test_patch_eval_date_recomputes_kind_and_conflict(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "A", "content": "isi"},
        cookies=cookies,
    )
    eid = r.json()["id"]
    r = client.patch(f"/api/evaluations/{eid}", json={"eval_date": "2026-12-20"}, cookies=cookies)
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "mingguan"  # Sunday
    # conflict: another row already on the new date
    client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-19", "title": "B", "content": "isi b"},
        cookies=cookies,
    )
    # moving eid onto a date already owned by another row -> 422
    r = client.patch(f"/api/evaluations/{eid}", json={"eval_date": "2026-12-19"}, cookies=cookies)
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"


def test_retry_enqueues(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations",
        json={"eval_date": "2026-12-22", "title": "A", "content": "isi"},
        cookies=cookies,
    )
    eid = r.json()["id"]
    ev = db.get(Evaluation, eid)
    ev.embed_status = "failed"
    ev.embed_error = "boom"
    db.commit()
    r = client.post(f"/api/evaluations/{eid}/retry", cookies=cookies)
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    db.expire_all()  # route committed in its own session; reload from DB
    ev = db.get(Evaluation, eid)
    assert ev.embed_status == "pending"
    assert ev.embed_error is None
    assert db.query(Job).filter(Job.kind == "ingest_evaluation").count() == 2


def test_requires_login(client, db):
    r = client.post(
        "/api/evaluations", json={"eval_date": "2026-12-22", "title": "A", "content": "isi"}
    )
    assert r.status_code == 401
    assert r.json()["code"] == "login_required"


def test_upload_txt(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations/upload",
        files={"file": ("catatan.txt", b"hello from txt", "text/plain")},
        data={"eval_date": "2026-12-22", "title": "Titik"},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "harian"
    ev = db.query(Evaluation).one()
    assert ev.content == "hello from txt"
    assert ev.title == "Titik"
    assert ev.created_via == "upload"


def test_upload_docx(client, db):
    import docx

    _, cookies = _user_cookies(client, db)
    doc = docx.Document()
    doc.add_paragraph("Isi dokumen docx")
    doc.add_paragraph("baris kedua")
    buf = io.BytesIO()
    doc.save(buf)
    r = client.post(
        "/api/evaluations/upload",
        files={
            "file": (
                "dok.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"eval_date": "2026-12-22"},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    ev = db.query(Evaluation).one()
    assert "Isi dokumen docx" in ev.content
    assert "baris kedua" in ev.content


def test_upload_pdf(client, db):
    import fitz

    _, cookies = _user_cookies(client, db)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Isi pdf test")
    r = client.post(
        "/api/evaluations/upload",
        files={"file": ("dok.pdf", doc.tobytes(), "application/pdf")},
        data={"eval_date": "2026-12-22"},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    ev = db.query(Evaluation).one()
    assert "Isi pdf test" in ev.content


def test_upload_image_transcribes_without_saving(client, db, llm):
    from app.config import get_settings

    user, cookies = _user_cookies(client, db)
    llm.scripted.append(
        lambda self: SimpleNamespace(
            content="TEKS HASIL TRANSCRIPTION", input_tokens=100, cached_tokens=0, output_tokens=50
        )
    )
    png = b"\x89PNG\r\n\x1a\n" + b"fake-image-data"
    r = client.post(
        "/api/evaluations/upload",
        files={"file": ("foto.png", png, "image/png")},
        data={"eval_date": "2026-12-22"},
        cookies=cookies,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["needs_confirmation"] is True
    assert body["transcription"] is True
    assert body["content"] == "TEKS HASIL TRANSCRIPTION"
    assert body["kind"] == "harian"
    # vision model used, nothing saved
    assert llm.calls[0]["model"] == get_settings().llm_vision_model
    assert db.query(Evaluation).count() == 0
    assert db.query(UsageEvent).filter(UsageEvent.kind == "transcribe").count() == 1


def test_upload_unsupported_extension(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.post(
        "/api/evaluations/upload",
        files={"file": ("evil.exe", b"xxxx", "application/octet-stream")},
        data={"eval_date": "2026-12-22"},
        cookies=cookies,
    )
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"


def test_calendar_kind(client, db):
    _, cookies = _user_cookies(client, db)
    r = client.get("/api/calendar/kind?date=2026-12-22", cookies=cookies)
    assert r.status_code == 200, r.text
    assert r.json() == {"date": "2026-12-22", "kind": "harian"}
    r = client.get("/api/calendar/kind?date=2026-12-31", cookies=cookies)
    assert r.json()["kind"] == "tahunan"
    # invalid date
    r = client.get("/api/calendar/kind?date=notadate", cookies=cookies)
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_date"
    # requires a principal
    r = client.get("/api/calendar/kind?date=2026-12-22")
    assert r.status_code == 401
    assert r.json()["code"] == "login_required"