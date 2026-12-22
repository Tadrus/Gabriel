"""evaluations HTTP routes.

All endpoints require a logged-in user (anon -> 401 ``login_required``). The
current user is resolved directly from the ``gabriel_session`` cookie by
querying ``AuthSession`` by sha256 hash, so we do not depend on the parallel
``app/auth/deps.py``.
"""
from __future__ import annotations

import base64
import hashlib
import uuid
from datetime import UTC, date, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import select

from app.calendar_rules import kind_for_date, today_wib
from app.config import EVAL_MAX_CHARS, MAX_ATTACH_BYTES
from app.db import get_db
from app.errors import ApiError
from app.evaluations import service
from app.evaluations.extract import extract_document, sniff_image_mime
from app.models import AuthSession, Evaluation, User
from app.pricing import llm_cost_usd
from app.quota import charge
from app.services import Services, get_services

router = APIRouter()

_COOKIE_SESSION = "gabriel_session"
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_TRANSCRIBE_PROMPT = "Salin teks pada gambar apa adanya. Jangan menambah atau mengubah."


class EvalCreate(BaseModel):
    eval_date: date | None = None
    title: str
    content: str


class EvalPatch(BaseModel):
    eval_date: date | None = None
    title: str | None = None
    content: str | None = None


def current_user(request: Request, db) -> User:
    cookie = request.cookies.get(_COOKIE_SESSION)
    if not cookie:
        raise ApiError("login_required", 401)
    token_hash = hashlib.sha256(cookie.encode()).hexdigest()
    user = db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(
            AuthSession.token_hash == token_hash,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(UTC),
        )
    )
    if user is None:
        raise ApiError("login_required", 401)
    return user


def _detail(ev: Evaluation) -> dict:
    return {
        "id": str(ev.id),
        "eval_date": ev.eval_date.isoformat(),
        "kind": ev.kind,
        "title": ev.title,
        "content": ev.content,
        "created_via": ev.created_via,
        "embed_status": ev.embed_status,
        "embed_after": ev.embed_after.isoformat() if ev.embed_after else None,
        "embed_error": ev.embed_error,
        "created_at": ev.created_at.isoformat(),
        "updated_at": ev.updated_at.isoformat(),
    }


def _summary(ev: Evaluation) -> dict:
    return {
        "id": str(ev.id),
        "eval_date": ev.eval_date.isoformat(),
        "kind": ev.kind,
        "title": ev.title,
        "embed_status": ev.embed_status,
        "created_via": ev.created_via,
    }


@router.post("/api/evaluations")
def create_evaluation(
    body: EvalCreate, request: Request, db=Depends(get_db),
) -> dict:
    user = current_user(request, db)
    result = service.save_evaluation(
        db, user_id=user.id, eval_date=body.eval_date,
        title=body.title, content=body.content, created_via="page",
    )
    return {
        "id": str(result.id), "kind": result.kind,
        "embed_status": result.embed_status, "replaced": result.replaced,
    }


@router.post("/api/evaluations/upload")
def upload_evaluation(
    request: Request,
    file: UploadFile = File(...),
    eval_date: date | None = Form(None),
    title: str | None = Form(None),
    db=Depends(get_db),
    services: Services = Depends(get_services),
) -> dict:
    user = current_user(request, db)
    data = file.file.read()
    if len(data) > MAX_ATTACH_BYTES:
        raise ApiError("too_long", 422)
    filename = file.filename or ""
    ext = Path(filename).suffix.lower()
    resolved_date = eval_date if eval_date is not None else today_wib()
    if resolved_date > today_wib():
        raise ApiError("invalid_date", 422)

    if ext in _IMAGE_EXTS:
        mime = sniff_image_mime(data)
        if mime is None:
            raise ApiError("invalid_request", 422)
        kind = kind_for_date(resolved_date)
        content = _transcribe(services, db, user.id, mime, data)
        return {
            "needs_confirmation": True,
            "content": content,
            "eval_date": resolved_date.isoformat(),
            "kind": kind,
            "transcription": True,
        }

    content = extract_document(filename, data)
    save_title = (title or Path(filename).stem or "Evaluasi").strip()
    result = service.save_evaluation(
        db, user_id=user.id, eval_date=resolved_date,
        title=save_title, content=content, created_via="upload",
    )
    return {
        "id": str(result.id), "kind": result.kind,
        "embed_status": result.embed_status, "replaced": result.replaced,
    }


def _transcribe(services: Services, db, user_id: uuid.UUID, mime: str, data: bytes) -> str:
    data_url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": _TRANSCRIBE_PROMPT},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        }
    ]
    model = services.settings.llm_vision_model
    result = services.llm.chat(model=model, messages=messages)
    cost = llm_cost_usd(
        "vision", result.input_tokens, result.cached_tokens, result.output_tokens
    )
    charge(
        db, user_id=user_id, model=model, kind="transcribe", cost_usd=cost,
        input_tokens=result.input_tokens, cached_tokens=result.cached_tokens,
        output_tokens=result.output_tokens,
    )
    return result.content


@router.get("/api/evaluations")
def list_evaluations(
    request: Request,
    from_: date | None = Query(None, alias="from"),
    to: date | None = Query(None),
    kind: str | None = Query(None),
    db=Depends(get_db),
) -> list[dict]:
    user = current_user(request, db)
    rows = service.list_evaluations(
        db, user.id, date_from=from_, date_to=to, kind=kind
    )
    return [_summary(ev) for ev in rows]


@router.get("/api/evaluations/{evaluation_id}")
def get_evaluation(
    evaluation_id: uuid.UUID, request: Request, db=Depends(get_db),
) -> dict:
    user = current_user(request, db)
    ev = service.get_evaluation(db, user.id, evaluation_id)
    return _detail(ev)


@router.patch("/api/evaluations/{evaluation_id}")
def patch_evaluation(
    evaluation_id: uuid.UUID, body: EvalPatch, request: Request, db=Depends(get_db),
) -> dict:
    user = current_user(request, db)
    ev = service.get_evaluation(db, user.id, evaluation_id)
    data = body.model_dump(exclude_unset=True)

    if "eval_date" in data and data["eval_date"] != ev.eval_date:
        new_date = data["eval_date"]
        if new_date > today_wib():
            raise ApiError("invalid_date", 422)
        conflict = db.scalar(
            select(Evaluation.id).where(
                Evaluation.user_id == user.id,
                Evaluation.eval_date == new_date,
                Evaluation.id != ev.id,
            )
        )
        if conflict is not None:
            raise ApiError("invalid_request", 422)
        ev.eval_date = new_date
        ev.kind = kind_for_date(new_date)

    content_changed = "content" in data
    if "title" in data:
        title = (data["title"] or "").strip()
        if not title:
            raise ApiError("invalid_request", 422)
        if len(title) > 200:
            raise ApiError("too_long", 422)
        ev.title = title
    if "content" in data:
        content = data["content"].strip()
        if not content:
            raise ApiError("invalid_request", 422)
        if len(content) > EVAL_MAX_CHARS:
            raise ApiError("too_long", 422)
        ev.content = content
        ev.embed_status = "pending"
        ev.embed_error = None
        ev.embed_after = None

    db.commit()
    db.refresh(ev)
    if content_changed:
        service.enqueue_ingest(db, ev.id, reindex=ev.on_source_id is not None)
    return _detail(ev)


@router.delete("/api/evaluations/{evaluation_id}")
def delete_evaluation(
    evaluation_id: uuid.UUID, request: Request, db=Depends(get_db),
) -> dict:
    user = current_user(request, db)
    service.delete_evaluation(db, user.id, evaluation_id)
    return {"ok": True}


@router.post("/api/evaluations/{evaluation_id}/retry")
def retry_evaluation(
    evaluation_id: uuid.UUID, request: Request, db=Depends(get_db),
) -> dict:
    user = current_user(request, db)
    ev = service.get_evaluation(db, user.id, evaluation_id)
    ev.embed_status = "pending"
    ev.embed_error = None
    ev.embed_after = None
    db.commit()
    service.enqueue_ingest(db, ev.id, reindex=ev.on_source_id is not None)
    return {"ok": True}