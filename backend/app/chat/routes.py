"""Chat routes: SSE ``POST /api/chat`` with attachments and guest support.

Owns the endpoint that the agent loop streams over. Principal resolution,
rate limits, attachment validation/storage, session ownership, and the
pre-stream quota headroom check all live here; the actual LLM turn is
delegated to ``app.agent.loop.run_agent_turn`` (which itself reserves and
settles quota per LLM call).
"""
from __future__ import annotations

import base64
import binascii
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.agent.loop import estimate_turn_cost, run_agent_turn
from app.auth import deps
from app.config import (
    DOC_MIMES,
    IMAGE_MIMES,
    MAX_ATTACH_BYTES,
    MAX_CHAT_IMAGES,
    MAX_MESSAGE_CHARS,
)
from app.db import get_db
from app.errors import ApiError
from app.evaluations.extract import extract_document, sniff_image_mime
from app.models import ChatAttachment, ChatSession, Message
from app.quota import ensure_headroom
from app.services import Services, get_services

router = APIRouter(prefix="/api")

CHAT_RATE_LIMIT = 30          # user messages per hour


class AttachmentModel(BaseModel):
    filename: str
    mime: str
    data_base64: str


class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1)
    images: list[AttachmentModel] = Field(default_factory=list)
    document: AttachmentModel | None = None


def _owned(session: ChatSession, principal: deps.Principal) -> bool:
    if principal.user_id is not None:
        return session.user_id == principal.user_id
    if principal.anon_id is not None:
        return session.anon_id == principal.anon_id
    return False


def _next_hour_reset(now: datetime) -> datetime:
    return (now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))


def _check_user_rate(db, user_id: uuid.UUID, now: datetime) -> None:
    count = db.scalar(
        select(func.count())
        .select_from(Message)
        .join(ChatSession, Message.session_id == ChatSession.id)
        .where(
            ChatSession.user_id == user_id,
            Message.role == "user",
            Message.created_at >= now - timedelta(hours=1),
        )
    )
    if (count or 0) >= CHAT_RATE_LIMIT:
        raise ApiError(
            "rate_limited", 429, reset_at=_next_hour_reset(now).isoformat()
        )


def _decode(data_base64: str) -> bytes:
    try:
        return base64.b64decode(data_base64)
    except binascii.Error:
        raise ApiError("invalid_request", 422)


def _store_attachment(settings, owner, message_id: uuid.UUID, filename: str, data: bytes) -> str:
    """Write an attachment under ``uploads_dir/<owner>/<message_id>.<ext>``.

    Returns the storage_path relative to ``uploads_dir``.
    """
    ext = Path(filename or "").suffix.lower()
    if not ext:
        ext = ".bin"
    safe_ext = "".join(ch for ch in ext if ch.isalnum() or ch == ".")
    if safe_ext in ("", "."):
        safe_ext = ".bin"
    owner_dir = Path(settings.uploads_dir) / str(owner)
    owner_dir.mkdir(parents=True, exist_ok=True)
    rel = f"{message_id}{safe_ext}"
    (owner_dir / rel).write_bytes(data)
    return f"{owner}/{rel}"


@router.post("/chat")
def create_chat(
    body: ChatRequest,
    request: Request,
    db=Depends(get_db),
    services: Services = Depends(get_services),
) -> StreamingResponse:
    principal = deps.ensure_anon_principal(request, db)
    now = datetime.now(UTC)

    if principal.is_user:
        _check_user_rate(db, principal.user_id, now)
    else:
        deps.check_anon_rate(
            db, deps.coerce_ip(request.client.host if request.client else None), now=now
        )

    if len(body.message) > MAX_MESSAGE_CHARS:
        raise ApiError("too_long", 422)

    if len(body.images) > MAX_CHAT_IMAGES:
        raise ApiError("too_long", 422)

    # --- decode + validate attachments -------------------------------------
    images: list[tuple[AttachmentModel, bytes, str]] = []
    for img in body.images:
        if img.mime not in IMAGE_MIMES:
            raise ApiError("invalid_request", 422)
        data = _decode(img.data_base64)
        if len(data) > MAX_ATTACH_BYTES:
            raise ApiError("too_long", 422)
        detected = sniff_image_mime(data)
        if detected is None:
            raise ApiError("invalid_request", 422)
        images.append((img, data, detected))

    document: tuple[AttachmentModel, bytes] | None = None
    if body.document is not None:
        if body.document.mime not in DOC_MIMES:
            raise ApiError("invalid_request", 422)
        data = _decode(body.document.data_base64)
        if len(data) > MAX_ATTACH_BYTES:
            raise ApiError("too_long", 422)
        document = (body.document, data)

    # --- session resolution ------------------------------------------------
    if body.session_id:
        try:
            session_id = uuid.UUID(body.session_id)
        except ValueError:
            raise ApiError("not_found", 404)
        chat_session = db.get(ChatSession, session_id)
        if chat_session is None or not _owned(chat_session, principal):
            raise ApiError("not_found", 404)
    else:
        chat_session = ChatSession(
            user_id=principal.user_id,
            anon_id=principal.anon_id,
            title=(body.message.strip()[:60] or "Percakapan baru"),
        )
        db.add(chat_session)
        db.flush()

    owner = principal.user_id or principal.anon_id
    user_message = Message(
        session_id=chat_session.id, role="user", content=body.message
    )
    db.add(user_message)
    db.flush()

    # --- persist attachments + files ---------------------------------------
    image_data_urls: list[str] = []
    attachment_text: str | None = None
    for img, data, detected in images:
        storage_path = _store_attachment(
            services.settings, owner, user_message.id, img.filename, data
        )
        db.add(ChatAttachment(
            message_id=user_message.id, kind="image", filename=img.filename,
            mime=detected, size_bytes=len(data), storage_path=storage_path,
        ))
        image_data_urls.append(
            f"data:{detected};base64,{base64.b64encode(data).decode()}"
        )
    if document is not None:
        doc, data = document
        extracted = extract_document(doc.filename, data)
        storage_path = _store_attachment(
            services.settings, owner, user_message.id, doc.filename, data
        )
        db.add(ChatAttachment(
            message_id=user_message.id, kind="document", filename=doc.filename,
            mime=doc.mime, size_bytes=len(data), storage_path=storage_path,
            extracted_text=extracted,
        ))
        attachment_text = extracted

    chat_session.updated_at = now
    db.commit()

    # --- pre-stream quota headroom (429 before any SSE byte) ---------------
    estimate_text = body.message
    if attachment_text:
        estimate_text += "\n" + attachment_text
    estimate = estimate_turn_cost(
        services, [{"role": "user", "content": estimate_text}],
        vision=bool(image_data_urls), images=len(image_data_urls),
    )
    ensure_headroom(
        db, user_id=principal.user_id, anon_id=principal.anon_id,
        estimate_usd=estimate,
    )

    def gen():
        for event in run_agent_turn(
            db, services, principal, chat_session, user_message,
            attachment_text=attachment_text, image_data_urls=image_data_urls,
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    stream = StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
    if principal.is_anon:
        deps.attach_anon_cookie(stream, request)
    return stream


@router.get("/attachments/{attachment_id}")
def get_attachment(
    attachment_id: uuid.UUID,
    request: Request,
    db=Depends(get_db),
    services: Services = Depends(get_services),
) -> FileResponse:
    principal = deps.get_principal(request, db)
    attachment = db.get(ChatAttachment, attachment_id)
    if attachment is None:
        raise ApiError("not_found", 404)
    message = db.get(Message, attachment.message_id)
    if message is None:
        raise ApiError("not_found", 404)
    session = db.get(ChatSession, message.session_id)
    if session is None or not _owned(session, principal):
        raise ApiError("not_found", 404)
    path = Path(services.settings.uploads_dir) / attachment.storage_path
    if not path.is_file():
        raise ApiError("not_found", 404)
    return FileResponse(path, media_type=attachment.mime, filename=attachment.filename)