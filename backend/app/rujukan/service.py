"""Rujukan search: ON retrieval + allowlist filter + rerank + optional summary.

Pinned by the backend contract (section 14) and plan section 11.6. Quota is
charged for embed + rerank up front (headroom is checked *before* any search,
so an exhausted user gets a 429 with no results). The summary is optional and
only produced when remaining quota covers it; citations are validated against
the returned results with the same ``citations.finalize`` rules as chat.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.agent.citations import RetrievedChunk, extract_ref, finalize
from app.agent.llm import LLMError
from app.auth.deps import Principal
from app.config import RERANK_CANDIDATES, RERANK_TOP
from app.errors import ApiError
from app.models import UsageEvent
from app.pricing import (
    embed_cost_usd,
    estimate_tokens,
    llm_cost_usd,
    rerank_cost_usd,
)
from app.quota import charge, ensure_headroom, quota_state, release, reserve, settle

RUJUKAN_RATE_LIMIT = 30       # rerank charges per hour per principal
SNIPPET_LEN = 600
DEDUPE_TEXT_LEN = 80
SUMMARY_SNIPPETS = 5
SUMMARY_OUTPUT_TOKENS = 300

SUMMARY_SYSTEM_PROMPT = (
    "Kamu adalah penulis ringkasan rujukan. Tulis ringkasan 2–3 kalimat dalam "
    "bahasa yang sama dengan pertanyaan pengguna. Ringkasan harus menyebut "
    "penanda [[n]] yang merujuk ke hasil yang mendukungnya. Jangan menambahkan "
    "fakta di luar hasil yang diberikan, dan jangan menulis paragraf panjang."
)


def _next_hour_reset(now: datetime) -> datetime:
    return (now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))


def _check_rate(db, principal: Principal, now: datetime) -> None:
    if principal.user_id is not None:
        col = UsageEvent.user_id
        pid = principal.user_id
    else:
        col = UsageEvent.anon_id
        pid = principal.anon_id
    count = db.scalar(
        select(func.count())
        .select_from(UsageEvent)
        .where(
            col == pid,
            UsageEvent.kind == "rerank",
            UsageEvent.created_at >= now - timedelta(hours=1),
        )
    )
    if (count or 0) >= RUJUKAN_RATE_LIMIT:
        raise ApiError(
            "rate_limited", 429, reset_at=_next_hour_reset(now).isoformat()
        )


def _estimate_search(query: str) -> Decimal:
    embed = embed_cost_usd(estimate_tokens(query))
    rerank = rerank_cost_usd(RERANK_CANDIDATES * 400)
    return embed + rerank


def _summary_estimate(joined_snippets: str) -> Decimal:
    input_tokens = estimate_tokens(joined_snippets) + 300
    return llm_cost_usd("text", input_tokens, 0, SUMMARY_OUTPUT_TOKENS)


def _summarize(db, services, principal: Principal, query: str, top_results: list[dict]) -> tuple[str | None, str | None]:
    """Produce an LLM summary, or (None, reason) without calling the LLM.

    Returns ``(summary, None)`` on success and ``(None, "quota" | "error")``
    otherwise.
    """
    snippets = top_results[:SUMMARY_SNIPPETS]
    numbered = "\n".join(
        f"[{r['rank']}] {r['kitab']} — {r['ref']}\n{r['snippet']}"
        for r in snippets
    )
    joined = "\n".join(r["snippet"] for r in snippets)
    estimate = _summary_estimate(joined)
    state = quota_state(
        db, user_id=principal.user_id, anon_id=principal.anon_id
    )
    if state.remaining_usd < estimate:
        return None, "quota"

    model = services.settings.llm_text_model
    user_id, anon_id = principal.user_id, principal.anon_id
    try:
        event_id = reserve(
            db, user_id=user_id, anon_id=anon_id, model=model,
            kind="summary", estimate_usd=estimate,
        )
    except Exception:
        return None, "error"
    try:
        result = services.llm.chat(
            model=model,
            messages=[
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": f"Pertanyaan: {query}\n\nHasil:\n{numbered}"},
            ],
        )
    except LLMError:
        release(db, event_id)
        return None, "error"

    cost = llm_cost_usd("text", result.input_tokens, result.cached_tokens, result.output_tokens)
    settle(
        db, event_id, input_tokens=result.input_tokens,
        cached_tokens=result.cached_tokens, output_tokens=result.output_tokens,
        cost_usd=cost, model=result.model,
    )

    retrieved = [
        RetrievedChunk(
            source_id=r["source_id"], kitab=r["kitab"], ref=r["ref"],
            text=r["snippet"], score=r["score"],
        )
        for r in snippets
    ]
    allowed = {r["source_id"] for r in snippets}
    validated = finalize(result.content or "", retrieved, allowed)
    return validated.content, None


def rujukan_search(
    db, services, principal: Principal, query: str, now: datetime | None = None,
) -> dict:
    now = now or datetime.now(UTC)
    _check_rate(db, principal, now)

    query = (query or "").strip()
    if len(query) < 2 or len(query) > 300:
        raise ApiError("invalid_request", 422)

    estimate = _estimate_search(query)
    ensure_headroom(
        db, user_id=principal.user_id, anon_id=principal.anon_id,
        estimate_usd=estimate,
    )

    allowlist = services.settings.allowlist
    on = services.on

    vector_hits = [
        h for h in on.search(query, type="vector", limit=30)
        if h.get("source_id") in allowlist
    ]
    text_hits = [
        h for h in on.search(query, type="text", limit=30)
        if h.get("source_id") in allowlist
    ]
    vector_source_ids = {h["source_id"] for h in vector_hits}

    candidates: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def _key(h: dict) -> tuple[str, str]:
        return (h["source_id"], (h.get("text") or "")[:DEDUPE_TEXT_LEN])

    for h in vector_hits + text_hits:
        key = _key(h)
        if key in seen:
            continue
        seen.add(key)
        candidates.append(h)
    candidates = candidates[:RERANK_CANDIDATES]

    # --- rerank (failure keeps ON order, reranked=False) -------------------
    reranked = True
    if candidates:
        documents = [c.get("text") or "" for c in candidates]
        tokens = estimate_tokens(query) + sum(estimate_tokens(d) for d in documents)
        try:
            scores = services.llm.rerank(query, documents)
            for i, c in enumerate(candidates):
                c["_rerank"] = scores[i] if i < len(scores) else c.get("score", 0.0)
            charge(
                db, user_id=principal.user_id, anon_id=principal.anon_id,
                model=services.settings.rerank_model, kind="rerank",
                cost_usd=rerank_cost_usd(tokens), input_tokens=tokens,
            )
            candidates.sort(key=lambda c: c.get("_rerank", 0.0), reverse=True)
        except LLMError:
            reranked = False
    else:
        reranked = True

    # --- charge embed (estimate-based, matches agent tools) ----------------
    embed_tokens = estimate_tokens(query)
    charge(
        db, user_id=principal.user_id, anon_id=principal.anon_id,
        model=services.settings.embed_model, kind="embed",
        cost_usd=embed_cost_usd(embed_tokens), input_tokens=embed_tokens,
    )

    top = candidates[:RERANK_TOP]
    results: list[dict] = []
    for i, h in enumerate(top):
        snippet = (h.get("text") or "")[:SNIPPET_LEN]
        source_id = h["source_id"]
        results.append({
            "rank": i + 1,
            "source_id": source_id,
            "kitab": allowlist.get(source_id) or h.get("title") or "",
            "ref": extract_ref(snippet),
            "snippet": snippet,
            "score": float(h.get("score", 0.0)),
            "embed_status": "embedded" if source_id in vector_source_ids else "text",
        })

    summary: str | None = None
    summary_unavailable: str | None = None
    if results:
        summary, summary_unavailable = _summarize(db, services, principal, query, results)

    return {
        "query": query,
        "summary": summary,
        "summary_unavailable": summary_unavailable,
        "reranked": reranked,
        "results": results,
    }