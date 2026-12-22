"""Agent tools: frozen schemas, execution, and deterministic step summaries.

``TOOL_SCHEMAS`` order is frozen (contract 7.2) so the prompt prefix is stable
for DeepSeek prompt caching. ``execute_tool`` returns ``(result_for_model,
step)``; the loop fills ``step["index"]`` and appends it to the trace. Every
embed/rerank call is charged through ``app.quota.charge`` with the real cost.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.citations import RetrievedChunk, extract_ref
from app.agent.llm import LLMError
from app.auth.deps import Principal
from app.config import KITAB_CANDIDATES, KITAB_TOP, RERANK_CANDIDATES
from app.evaluations import service as eval_service
from app.models import ChatSession, Evaluation, Message
from app.pricing import embed_cost_usd, estimate_tokens, rerank_cost_usd
from app.services import Services

PREVIEW_LEN = 160
PREVIEW_COUNT = 3
KITAB_TEXT_LEN = 1200


@dataclass
class ToolContext:
    db: Session
    services: Services
    principal: Principal
    retrieved: list[RetrievedChunk] = field(default_factory=list)
    session_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None


def _schema(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


TOOL_SCHEMAS: list[dict] = [
    _schema(
        "search_kitab",
        "Cari kutipan keislaman (Al-Qur'an, Asbabun Nuzul, Kutubut Tis'ah) dalam korpus kitab. "
        "Wajib dipakai untuk pertanyaan keislaman.",
        {
            "query": {"type": "string", "description": "Pertanyaan atau kata kunci pencarian."},
            "limit": {"type": "integer", "description": "Maksimal hasil, 1–8 (default 8)."},
        },
        ["query"],
    ),
    _schema(
        "search_evaluasi",
        "Cari isi evaluasi/muhasabah pribadi pengguna (harian/mingguan/bulanan/tahunan). "
        "Memerlukan login.",
        {
            "query": {"type": "string", "description": "Kata kunci pencarian."},
            "limit": {"type": "integer", "description": "Maksimal hasil, 1–8 (default 8)."},
        },
        ["query"],
    ),
    _schema(
        "read_evaluation",
        "Baca isi lengkap satu evaluasi/muhasabah pengguna berdasarkan tanggal atau id. "
        "Memerlukan login.",
        {
            "eval_date": {"type": "string", "description": "Tanggal evaluasi, format YYYY-MM-DD."},
            "evaluation_id": {"type": "string", "description": "UUID evaluasi."},
        },
        [],
    ),
    _schema(
        "list_evaluations",
        "Daftar ringkas evaluasi/muhasabah pengguna, opsional difilter tanggal/jenis. "
        "Memerlukan login.",
        {
            "from": {"type": "string", "description": "Dari tanggal YYYY-MM-DD."},
            "to": {"type": "string", "description": "Sampai tanggal YYYY-MM-DD."},
            "kind": {"type": "string", "description": "harian/mingguan/bulanan/tahunan."},
        },
        [],
    ),
    _schema(
        "list_sessions",
        "Daftar sesi percakapan pengguna.",
        {"limit": {"type": "integer", "description": "Maksimal sesi, 1–20 (default 20)."}},
        [],
    ),
    _schema(
        "read_session",
        "Baca transkrip lengkap satu sesi percakapan milik pengguna.",
        {"session_id": {"type": "string", "description": "UUID sesi percakapan."}},
        ["session_id"],
    ),
    _schema(
        "save_evaluation",
        "Simpan evaluasi/muhasabah pengguna. WAJIB konfirmasi pengguna terlebih dahulu. "
        "Memerlukan login.",
        {
            "eval_date": {"type": "string", "description": "Tanggal YYYY-MM-DD (default hari ini)."},
            "title": {"type": "string", "description": "Judul, 1–200 karakter."},
            "content": {"type": "string", "description": "Isi, 1–60000 karakter."},
            "replace": {"type": "boolean", "description": "Timpa bila sudah ada di tanggal itu."},
        },
        ["title", "content"],
    ),
    _schema(
        "memory",
        "Kelola memori pengguna: add/patch/remove pada store 'user' (fakta) atau 'notes'. "
        "Memerlukan login.",
        {
            "store": {"type": "string", "enum": ["user", "notes"], "description": "Tempat memori."},
            "action": {"type": "string", "enum": ["add", "patch", "remove"], "description": "Aksi."},
            "content": {"type": "string", "description": "Teks baru (add/patch)."},
            "old_text": {"type": "string", "description": "Teks yang diganti/dihapus (patch/remove)."},
        },
        ["store", "action"],
    ),
]


def _step(name: str, args: dict, summary: str, result_count: int | None, preview: list[str]) -> dict:
    return {
        "index": None,
        "kind": "tool",
        "tool": name,
        "input": args,
        "summary": summary,
        "duration_ms": 0,
        "result_count": result_count,
        "preview": preview[:PREVIEW_COUNT],
    }


def _previews(items: list[dict], text_key: str) -> list[str]:
    out = []
    for item in items:
        text = (item.get(text_key) or "").strip()
        if not text:
            continue
        out.append(text[:PREVIEW_LEN])
        if len(out) >= PREVIEW_COUNT:
            break
    return out


def _login_required() -> tuple[dict, dict]:
    result = {"error": "login_required"}
    return result, _step("", {}, "Memerlukan login", None, [])


def _charge(ctx: ToolContext, model: str, kind: str, cost_usd, tokens: int) -> None:
    from app import quota

    quota.charge(
        ctx.db,
        user_id=ctx.principal.user_id,
        anon_id=ctx.principal.anon_id,
        model=model, kind=kind, cost_usd=cost_usd, input_tokens=tokens,
    )


def _search_kitab(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    query = str(args.get("query") or "").strip()
    try:
        limit = min(max(int(args.get("limit", KITAB_TOP)), 1), KITAB_TOP)
    except (TypeError, ValueError):
        limit = KITAB_TOP
    if not query:
        result = {"results": [], "count": 0}
        return result, _step("search_kitab", args, "Kueri kosong", 0, [])

    allowlist = ctx.services.settings.allowlist
    on = ctx.services.on
    hits = [h for h in on.search(query, type="vector", limit=KITAB_CANDIDATES)
            if h.get("source_id") in allowlist]
    if not hits:
        hits = [h for h in on.search(query, type="text", limit=KITAB_CANDIDATES)
                if h.get("source_id") in allowlist]

    _embed_tokens = estimate_tokens(query)
    _charge(ctx, ctx.services.settings.embed_model, "embed", embed_cost_usd(_embed_tokens), _embed_tokens)

    texts = [h.get("text", "") for h in hits[:RERANK_CANDIDATES]]
    if texts:
        try:
            scores = ctx.services.llm.rerank(query, texts)
            for i, h in enumerate(hits[:RERANK_CANDIDATES]):
                h["_rerank"] = scores[i] if i < len(scores) else h.get("score", 0.0)
            rerank_tokens = estimate_tokens(query) + sum(estimate_tokens(t) for t in texts)
            _charge(ctx, ctx.services.settings.rerank_model, "rerank", rerank_cost_usd(rerank_tokens), rerank_tokens)
            hits = sorted(
                hits[:RERANK_CANDIDATES], key=lambda h: h.get("_rerank", 0.0), reverse=True
            )
        except LLMError:
            pass  # rerank failure -> keep ON order

    hits = hits[:limit]
    results = []
    for h in hits:
        text = (h.get("text") or "")[:KITAB_TEXT_LEN]
        source_id = h["source_id"]
        kitab = allowlist.get(source_id) or h.get("title") or ""
        ref = extract_ref(text)
        results.append({
            "source_id": source_id, "kitab": kitab, "ref": ref,
            "text": text, "score": float(h.get("score", 0.0)),
        })
        ctx.retrieved.append(RetrievedChunk(
            source_id=source_id, kitab=kitab, ref=ref, text=text,
            score=float(h.get("score", 0.0)),
        ))

    step = _step(
        "search_kitab", args,
        f"Mencari '{query}' di kitab → {len(results)} rujukan",
        len(results), _previews(results, "text"),
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return {"results": results, "count": len(results)}, step


def _search_evaluasi(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    user_id = ctx.principal.user_id
    if user_id is None:
        return _login_required()
    query = str(args.get("query") or "").strip()
    try:
        limit = min(max(int(args.get("limit", KITAB_TOP)), 1), KITAB_TOP)
    except (TypeError, ValueError):
        limit = KITAB_TOP
    if not query:
        result = {"results": [], "count": 0}
        return result, _step("search_evaluasi", args, "Kueri kosong", 0, [])

    on = ctx.services.on
    allowed = eval_service.evaluation_source_ids(ctx.db, user_id)
    hits = [h for h in on.search(query, type="vector", limit=KITAB_CANDIDATES)
            if h.get("source_id") in allowed]
    if not hits:
        hits = [h for h in on.search(query, type="text", limit=KITAB_CANDIDATES)
                if h.get("source_id") in allowed]

    _embed_tokens = estimate_tokens(query)
    _charge(ctx, ctx.services.settings.embed_model, "embed", embed_cost_usd(_embed_tokens), _embed_tokens)
    hits = hits[:limit]

    results = []
    for h in hits:
        source_id = h["source_id"]
        ev = allowed[source_id]
        kitab = f"Evaluasi {ev.kind} {ev.eval_date.isoformat()}"
        text = (h.get("text") or "")[:KITAB_TEXT_LEN]
        results.append({
            "evaluation_id": str(ev.id), "eval_date": ev.eval_date.isoformat(),
            "kind": ev.kind, "text": text, "score": float(h.get("score", 0.0)),
        })
        ctx.retrieved.append(RetrievedChunk(
            source_id=source_id, kitab=kitab,
            ref=f"{ev.kind} {ev.eval_date.isoformat()}",
            text=text, score=float(h.get("score", 0.0)),
        ))

    step = _step(
        "search_evaluasi", args,
        f"Mencari '{query}' di evaluasi → {len(results)} hasil",
        len(results), _previews(results, "text"),
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return {"results": results, "count": len(results)}, step


def _read_evaluation(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    user_id = ctx.principal.user_id
    if user_id is None:
        return _login_required()
    evaluation_id = args.get("evaluation_id")
    eval_date = args.get("eval_date")
    ev: Evaluation | None = None
    if evaluation_id:
        try:
            ev = eval_service.get_evaluation(ctx.db, user_id, uuid.UUID(str(evaluation_id)))
        except Exception:
            ev = None
    elif eval_date:
        try:
            d = date.fromisoformat(str(eval_date))
        except ValueError:
            d = None
        if d is not None:
            ev = ctx.db.scalar(select(Evaluation).where(
                Evaluation.user_id == user_id, Evaluation.eval_date == d,
            ))
    if ev is None:
        result = {"error": "not_found"}
        return result, _step("read_evaluation", args, "Evaluasi tidak ditemukan", None, [])
    result = {
        "id": str(ev.id), "eval_date": ev.eval_date.isoformat(), "kind": ev.kind,
        "title": ev.title, "content": ev.content,
    }
    step = _step(
        "read_evaluation", args,
        f"Membaca evaluasi {ev.kind} {ev.eval_date.isoformat()}",
        1, [ev.title[:PREVIEW_LEN]],
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return result, step


def _list_evaluations(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    user_id = ctx.principal.user_id
    if user_id is None:
        return _login_required()
    date_from = args.get("from")
    date_to = args.get("to")
    kind = args.get("kind")

    def _parse(value):
        if not value:
            return None
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            return None

    rows = eval_service.list_evaluations(
        ctx.db, user_id, date_from=_parse(date_from), date_to=_parse(date_to),
        kind=(kind or None),
    )
    results = [
        {"id": str(e.id), "eval_date": e.eval_date.isoformat(), "kind": e.kind, "title": e.title}
        for e in rows
    ]
    step = _step(
        "list_evaluations", args, f"Menampilkan {len(results)} evaluasi",
        len(results), [r["title"][:PREVIEW_LEN] for r in results],
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return {"evaluations": results}, step


def _list_sessions(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    try:
        limit = min(max(int(args.get("limit", 20)), 1), 20)
    except (TypeError, ValueError):
        limit = 20
    if ctx.principal.user_id is None and ctx.principal.anon_id is None:
        results: list[dict] = []
        step = _step("list_sessions", args, "Menampilkan 0 sesi", 0, [])
        step["duration_ms"] = int((time.monotonic() - started) * 1000)
        return {"sessions": results}, step
    stmt = select(ChatSession)
    if ctx.principal.user_id is not None:
        stmt = stmt.where(ChatSession.user_id == ctx.principal.user_id)
    else:
        stmt = stmt.where(ChatSession.anon_id == ctx.principal.anon_id)
    rows = ctx.db.scalars(stmt.order_by(ChatSession.updated_at.desc()).limit(limit)).all()
    results = [
        {"id": str(s.id), "title": s.title, "updated_at": s.updated_at.isoformat()}
        for s in rows
    ]
    step = _step(
        "list_sessions", args, f"Menampilkan {len(results)} sesi",
        len(results), [s["title"][:PREVIEW_LEN] for s in results],
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return {"sessions": results}, step


def _read_session(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    try:
        session_id = uuid.UUID(str(args.get("session_id")))
    except (TypeError, ValueError):
        result = {"error": "not_found"}
        return result, _step("read_session", args, "Sesi tidak ditemukan", None, [])
    session = ctx.db.get(ChatSession, session_id)
    if session is None or not _owns(ctx, session):
        result = {"error": "not_found"}
        return result, _step("read_session", args, "Sesi tidak ditemukan", None, [])
    messages = ctx.db.scalars(
        select(Message).where(Message.session_id == session_id)
        .order_by(Message.created_at)
    ).all()
    transcript = [{"role": m.role, "content": (m.content or "")[:4000]} for m in messages]
    result = {"id": str(session.id), "title": session.title, "messages": transcript}
    step = _step(
        "read_session", args, f"Membaca sesi '{session.title}'",
        len(messages),
        [t["content"][:PREVIEW_LEN] for t in transcript[:PREVIEW_COUNT]],
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return result, step


def _save_evaluation(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    user_id = ctx.principal.user_id
    if user_id is None:
        return _login_required()
    title = str(args.get("title") or "").strip()
    content = str(args.get("content") or "").strip()
    replace = bool(args.get("replace", False))
    eval_date = args.get("eval_date")
    d = None
    if eval_date:
        try:
            d = date.fromisoformat(str(eval_date))
        except ValueError:
            d = None
    if d is not None:
        existing = ctx.db.scalar(select(Evaluation).where(
            Evaluation.user_id == user_id, Evaluation.eval_date == d,
        ))
        if existing is not None and not replace:
            result = {"exists": True, "id": str(existing.id), "title": existing.title}
            step = _step(
                "save_evaluation", args,
                f"Evaluasi {d.isoformat()} sudah ada; menunggu konfirmasi",
                1, [existing.title[:PREVIEW_LEN]],
            )
            step["duration_ms"] = int((time.monotonic() - started) * 1000)
            return result, step
    saved = eval_service.save_evaluation(
        ctx.db, user_id=user_id, eval_date=d, title=title, content=content,
        created_via="agent", replace=True,
    )
    result = {"id": str(saved.id), "kind": saved.kind, "replaced": saved.replaced}
    step = _step(
        "save_evaluation", args, f"Menyimpan evaluasi {saved.kind}",
        1, [title[:PREVIEW_LEN]],
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return result, step


def _memory(ctx: ToolContext, args: dict) -> tuple[dict, dict]:
    started = time.monotonic()
    user_id = ctx.principal.user_id
    if user_id is None:
        return _login_required()
    from app.agent import memory as memory_api

    store = args.get("store")
    action = args.get("action")
    content = args.get("content")
    old_text = args.get("old_text")
    result = memory_api.apply_memory_op(
        ctx.db, user_id, str(store), str(action),
        content=str(content) if content is not None else None,
        old_text=str(old_text) if old_text is not None else None,
    )
    if not isinstance(result, dict):
        result = {"ok": True}
    step = _step(
        "memory", args, f"Memori {store} {action}",
        None, [str(result.get("ok", ""))[:PREVIEW_LEN]],
    )
    step["duration_ms"] = int((time.monotonic() - started) * 1000)
    return result, step


def _owns(ctx: ToolContext, session: ChatSession) -> bool:
    if ctx.principal.user_id is not None:
        return session.user_id == ctx.principal.user_id
    if ctx.principal.anon_id is not None:
        return session.anon_id == ctx.principal.anon_id
    return False


_TOOL_FUNCS = {
    "search_kitab": _search_kitab,
    "search_evaluasi": _search_evaluasi,
    "read_evaluation": _read_evaluation,
    "list_evaluations": _list_evaluations,
    "list_sessions": _list_sessions,
    "read_session": _read_session,
    "save_evaluation": _save_evaluation,
    "memory": _memory,
}


def execute_tool(ctx: ToolContext, name: str, args: dict) -> tuple[dict, dict]:
    func = _TOOL_FUNCS.get(name)
    if func is None:
        step = _step(name, args, f"Tool tidak dikenal: {name}", None, [])
        return {"error": "unknown_tool"}, step
    return func(ctx, args)