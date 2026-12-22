"""Agent loop: quota-guarded LLM tool rounds, condense, citation, SSE events.

Every LLM call is reserved through ``app.quota.reserve`` with the estimated
cost and settled with the real usage numbers (``pricing.llm_cost_usd``).
``LLMError`` releases the reservation and yields ``model_error`` without
saving an assistant message. When ``search_kitab`` was used but no citation
survives validation, the answer is regenerated once; if still empty the loop
yields ``no_reference`` and does not save an assistant message.
"""
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Iterator

from sqlalchemy import select

from app import quota
from app.agent import citations, prompt
from app.agent.citations import RetrievedChunk
from app.agent.llm import LLMError, LLMResult
from app.agent.memory import get_memory
from app.agent.tools import TOOL_SCHEMAS, ToolContext, execute_tool
from app.auth.deps import Principal
from app.config import IMAGE_TOKEN_ESTIMATE
from app.errors import ApiError
from app.models import ChatSession, Message
from app.pricing import estimate_tokens, llm_cost_usd

OUTPUT_ESTIMATE = 600          # output-token estimate for quota reserve
DELTA_CHUNK = 80               # delta event chunk size (chars)
CONDENSE_OUTPUT = 2000         # max summary output tokens

CONDENSE_PROMPT = (
    "Ringkas percakapan berikut secara padat dalam bahasa yang sama. "
    "Pertahankan fakta penting tentang pengguna, topik yang dibahas, dan "
    "keputusan. Hasil ringkasan dipakai sebagai konteks percakapan sebelumnya."
)

CORRECTION_NOTE = (
    "[Instruksi koreksi] Kamu memakai tool search_kitab pada turn ini tetapi "
    "jawabanmu tidak memiliki rujukan yang terverifikasi. Tulis ulang jawaban "
    "sambil mengutip VERBATIM teks dari hasil pencarian pada turn ini "
    "(minimal 4 kata Arab atau 8 kata terjemahan), lengkap dengan penanda "
    "inline [[n]] dan blok JSON citations di akhir jawaban."
)


def _principal_ids(principal: Principal) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    return principal.user_id, principal.anon_id


def _content_tokens(content) -> int:
    """Token estimate for a message ``content`` that may be a string or the
    multimodal content-part list. Image parts carry base64 payloads that are not
    billed as text tokens, so only the ``text`` parts count."""
    if isinstance(content, list):
        return sum(
            estimate_tokens(str(p.get("text") or ""))
            for p in content if isinstance(p, dict) and p.get("type") == "text"
        )
    return estimate_tokens(str(content or ""))


def estimate_turn_cost(
    services, messages: list[dict], vision: bool = False, images: int = 0,
) -> Decimal:
    """Estimated USD cost of one chat call over ``messages`` (quota headroom).

    ``images`` counts the image parts (used for the per-image token estimate
    when ``vision`` is on); a vision call with no explicit count is treated as
    one image to stay backward compatible.
    """
    settings = services.settings
    kind = "vision" if vision else "text"
    total = sum(_content_tokens(m.get("content")) for m in messages)
    if vision:
        total += IMAGE_TOKEN_ESTIMATE * (images or 1)
    return llm_cost_usd(kind, total, 0, OUTPUT_ESTIMATE)


def _tail_messages(history: list, tail_tokens: int) -> list:
    if not history:
        return []
    tail = []
    acc = 0
    for m in reversed(history):
        tail.append(m)
        acc += estimate_tokens(m.content or "")
        if acc >= tail_tokens:
            break
    tail.reverse()
    return tail


def _prompt_tokens(messages: list[dict]) -> int:
    return sum(_content_tokens(m.get("content")) for m in messages)


def _build_prompt(settings, memory, summary, history, user_text, attachment_text,
                  extra_user_note=None, image_data_urls=None) -> list[dict]:
    """Build messages; hard cap at context_limit_tokens drops oldest history."""
    history = list(history)
    messages = prompt.build_messages(
        memory=memory, summary=summary, history=history, user_text=user_text,
        attachment_text=attachment_text, extra_user_note=extra_user_note,
        image_data_urls=image_data_urls,
    )
    while _prompt_tokens(messages) > settings.context_limit_tokens and len(history) > 1:
        history = history[1:]
        messages = prompt.build_messages(
            memory=memory, summary=summary, history=history, user_text=user_text,
            attachment_text=attachment_text, extra_user_note=extra_user_note,
            image_data_urls=image_data_urls,
        )
    return messages


def condense_if_needed(db, services, principal: Principal, chat_session: ChatSession,
                       now: datetime | None = None) -> bool:
    """Summarize the part older than the tail into ``chat_sessions.summary``.

    Returns True when condensing was attempted (summary written, or the LLM
    failed — the loop then keeps only the tail in the prompt; messages are
    never deleted).
    """
    settings = services.settings
    user_id, anon_id = _principal_ids(principal)
    history = db.scalars(
        select(Message).where(Message.session_id == chat_session.id)
        .order_by(Message.created_at)
    ).all()
    # Prefer the provider-reported prompt_tokens of the newest assistant message
    # that recorded them (plan 7.6); fall back to a local estimate only when no
    # assistant message in the session has input_tokens yet.
    provider_tokens: int | None = None
    for m in history:
        if m.role == "assistant" and m.input_tokens is not None:
            provider_tokens = m.input_tokens
    total = (
        provider_tokens if provider_tokens is not None
        else sum(estimate_tokens(m.content or "") for m in history)
    )
    if total < settings.condense_trigger_tokens:
        return False

    tail = _tail_messages(history, settings.condense_tail_tokens)
    old = [m for m in history if m not in tail]
    if not old:
        return True  # nothing worth summarizing; hard cap trims the prompt

    old_text = "\n".join(f"{m.role}: {m.content}" for m in old)
    messages = [
        {"role": "system", "content": CONDENSE_PROMPT},
        {"role": "user", "content": old_text},
    ]
    model = settings.llm_text_model
    estimate = llm_cost_usd("text", estimate_tokens(old_text) + 300, 0, CONDENSE_OUTPUT)
    event_id = quota.reserve(
        db, user_id=user_id, anon_id=anon_id, model=model, kind="condense",
        estimate_usd=estimate, session_id=chat_session.id, now=now,
    )
    try:
        result = services.llm.chat(model=model, messages=messages)
    except LLMError:
        quota.release(db, event_id)
        return True
    cost = llm_cost_usd("text", result.input_tokens, result.cached_tokens, result.output_tokens)
    quota.settle(
        db, event_id, input_tokens=result.input_tokens, cached_tokens=result.cached_tokens,
        output_tokens=result.output_tokens, cost_usd=cost, model=result.model,
    )
    summary = result.content.strip()
    while estimate_tokens(summary) > CONDENSE_OUTPUT and summary:
        summary = summary[:-400].rstrip()
    chat_session.summary = summary
    db.commit()
    return True


def _invoke_llm(db, services, principal: Principal, chat_session: ChatSession,
                user_message: Message, messages: list[dict], kind: str, model: str,
                vision: bool, tools: list[dict] | None = None,
                images: int = 0) -> LLMResult:
    """Reserve -> call -> settle. Raises LLMError (reservation already released)."""
    user_id, anon_id = _principal_ids(principal)
    estimate = estimate_turn_cost(services, messages, vision, images=images)
    event_id = quota.reserve(
        db, user_id=user_id, anon_id=anon_id, model=model, kind=kind,
        estimate_usd=estimate, session_id=chat_session.id, message_id=user_message.id,
    )
    try:
        result = services.llm.chat(
            model=model, messages=messages,
            tools=tools if tools is not None else TOOL_SCHEMAS,
        )
    except LLMError:
        quota.release(db, event_id)
        raise
    cost_kind = "vision" if vision else "text"
    cost = llm_cost_usd(
        cost_kind, result.input_tokens, result.cached_tokens, result.output_tokens
    )
    quota.settle(
        db, event_id, input_tokens=result.input_tokens, cached_tokens=result.cached_tokens,
        output_tokens=result.output_tokens, cost_usd=cost, model=result.model,
    )
    return result


def _think_step(index: int, summary: str, result_count: int | None = None) -> dict:
    return {
        "index": index, "kind": "think", "tool": None, "input": {},
        "summary": summary, "duration_ms": 0, "result_count": result_count, "preview": [],
    }


def run_agent_turn(db, services, principal: Principal, chat_session: ChatSession,
                   user_message: Message, attachment_text: str | None = None,
                   image_data_urls: list[str] | None = None) -> Iterator[dict]:
    settings = services.settings
    vision = bool(image_data_urls)
    kind = "vision" if vision else "chat"
    model = settings.llm_vision_model if vision else settings.llm_text_model
    user_id, anon_id = _principal_ids(principal)

    image_count = len(image_data_urls or [])
    memory = get_memory(db, user_id) if user_id is not None else {}
    try:
        condensed = condense_if_needed(db, services, principal, chat_session)
    except ApiError as err:
        # condense reserves its own quota; a charge failing there must not kill
        # the stream — surface it as a normal error event.
        yield {"type": "error", "code": err.code, **err.extra}
        return
    summary = chat_session.summary or ""

    history = list(db.scalars(
        select(Message).where(
            Message.session_id == chat_session.id, Message.id != user_message.id,
        ).order_by(Message.created_at)
    ).all())
    if condensed:
        history = _tail_messages(history, settings.condense_tail_tokens)

    ctx = ToolContext(
        db=db, services=services, principal=principal, retrieved=[],
        session_id=chat_session.id, message_id=user_message.id,
    )
    trace: list[dict] = []
    index = 0

    if condensed:
        step = _think_step(index, "Konteks diringkas")
        trace.append(step)
        index += 1
        yield {"type": "step", "step": step}

    messages = _build_prompt(
        settings, memory, summary, history, user_message.content, attachment_text,
        image_data_urls=image_data_urls,
    )
    search_used = False
    final_result: LLMResult | None = None

    for _round in range(settings.max_tool_rounds):
        try:
            result = _invoke_llm(
                db, services, principal, chat_session, user_message,
                messages, kind, model, vision, images=image_count,
            )
        except LLMError:
            yield {"type": "error", "code": "model_error"}
            return
        if not result.tool_calls:
            final_result = result
            break
        tool_msgs: list[dict] = []
        for tc in result.tool_calls:
            try:
                tool_result, step = execute_tool(ctx, tc.name, tc.arguments)
            except ApiError as err:
                # a tool charge (embed/rerank) ran out of quota mid-stream: end
                # the SSE with the quota error instead of dying on the wire.
                yield {"type": "error", "code": err.code, **err.extra}
                return
            step["index"] = index
            index += 1
            trace.append(step)
            if tc.name == "search_kitab":
                search_used = True
            yield {"type": "step", "step": step}
            tool_msgs.append({
                "role": "assistant",
                "content": result.content or None,
                "tool_calls": [{
                    "id": tc.id, "type": "function",
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                }],
            })
            tool_msgs.append({
                "role": "tool", "tool_call_id": tc.id,
                "content": json.dumps(tool_result, ensure_ascii=False),
            })
        messages = messages + tool_msgs
    else:
        # max tool rounds exhausted while still requesting tools: force an answer
        try:
            final_result = _invoke_llm(
                db, services, principal, chat_session, user_message,
                messages, kind, model, vision, tools=None, images=image_count,
            )
        except LLMError:
            yield {"type": "error", "code": "model_error"}
            return

    think = _think_step(index, "Menyusun jawaban")
    trace.append(think)
    index += 1
    yield {"type": "step", "step": think}

    allowed = {c.source_id for c in ctx.retrieved}
    citation_result = citations.finalize(final_result.content or "", ctx.retrieved, allowed)

    if search_used and citation_result.valid == 0:
        regen_msgs = list(messages) + [{"role": "user", "content": CORRECTION_NOTE}]
        try:
            regen = _invoke_llm(
                db, services, principal, chat_session, user_message,
                regen_msgs, kind, model, vision, images=image_count,
            )
        except LLMError:
            yield {"type": "error", "code": "model_error"}
            return
        final_result = regen
        citation_result = citations.finalize(regen.content or "", ctx.retrieved, allowed)

    if search_used and citation_result.valid == 0:
        yield {"type": "error", "code": "no_reference"}
        return

    verify = _think_step(
        index, f"{citation_result.valid} dari {citation_result.total} rujukan terverifikasi",
        citation_result.valid,
    )
    trace.append(verify)
    yield {"type": "step", "step": verify}

    assistant_msg = Message(
        session_id=chat_session.id, role="assistant",
        content=citation_result.content,
        citations=citation_result.citations,
        trace=trace,
        model=final_result.model,
        input_tokens=final_result.input_tokens,
        output_tokens=final_result.output_tokens,
    )
    db.add(assistant_msg)
    chat_session.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(assistant_msg)

    for c in citation_result.citations:
        yield {"type": "citation", "citation": c}

    text = citation_result.content
    for i in range(0, len(text), DELTA_CHUNK):
        yield {"type": "delta", "text": text[i:i + DELTA_CHUNK]}

    yield {"type": "done", "message_id": str(assistant_msg.id), "session_id": str(chat_session.id)}