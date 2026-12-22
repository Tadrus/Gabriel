"""Citation contract and validation (plan section 8).

The model must cite Islamic claims with inline ``[[n]]`` markers plus a
trailing fenced JSON block holding ``{"citations": [...]}``. The server
validates each ``quote`` verbatim (harakat/tatweel-insensitive) against the
chunks retrieved *this turn*, drops invalid citations and their inline
markers, renumbers the survivors, and strips orphan markers.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

# Arabic diacritics U+064B..U+0652 and tatweel U+0640
_ARABIC_NOISE = re.compile(r"[\u064b-\u0652\u0640]+")
_ARABIC_CHARS = re.compile(r"[\u0600-\u06ff]")
_WHITESPACE = re.compile(r"\s+")

# Inline marker [[n]] where n is a positive integer.
_MARKER = re.compile(r"\[\[(\d+)\]\]")
# A leftover [[...]] with no digits inside (orphan / malformed). Digit markers
# are handled by _MARKER above; this only strips non-numeric leftovers.
_ORPHAN = re.compile(r"\[\[[^0-9]*\]\]")

# A fenced code block whose body contains a "citations" key.
_FENCED_JSON = re.compile(
    r"```(?:json)?\s*\n(\{.*\"citations\".*?\})\s*\n```", re.DOTALL
)

# Minimal quote length to count as a real citation.
MIN_ARABIC_WORDS = 4
MIN_TRANSLATION_WORDS = 8


@dataclass
class RetrievedChunk:
    source_id: str
    kitab: str
    ref: str
    text: str
    score: float = 0.0


@dataclass
class CitationResult:
    content: str
    citations: list[dict]
    total: int
    valid: int


def normalize_arabic(text: str) -> str:
    """Strip Arabic diacritics + tatweel, collapse whitespace, strip, casefold."""
    text = _ARABIC_NOISE.sub("", text)
    text = _WHITESPACE.sub(" ", text).strip()
    return text.casefold()


def split_arabic(text: str) -> tuple[str, str]:
    """Return (arabic runs, remaining text trimmed to 1200 chars)."""
    runs = [r.strip() for r in re.split(r"[^\u0600-\u06ff]+", text) if r.strip()]
    arabic = " ".join(runs)
    rest = _ARABIC_CHARS.sub(" ", text)
    rest = _WHITESPACE.sub(" ", rest).strip()[:1200]
    return arabic, rest


def extract_ref(text: str) -> str:
    """Best-effort reference token: ``S:<surah>:<ayah>`` -> ``<surah>:<ayah>``."""
    m = re.search(r"\bS:\s*(\d+)\s*:\s*(\d+)", text)
    if m:
        return f"{m.group(1)}:{m.group(2)}"
    m = re.search(r"\bhadits?\s+(\d+)", text, re.IGNORECASE)
    if m:
        return f"hadits {m.group(1)}"
    m = re.search(r"hadith_uid\s*[:=]?\s*(\d+)", text, re.IGNORECASE)
    if m:
        return f"hadits {m.group(1)}"
    return ""


def parse_model_output(content: str) -> tuple[str, list[dict]]:
    """Strip the last fenced JSON block containing "citations"."""
    matches = list(_FENCED_JSON.finditer(content))
    candidates: list[dict] = []
    if not matches:
        return content, candidates
    block = matches[-1]
    text = content[: block.start()].rstrip() + content[block.end():].rstrip()
    try:
        parsed = json.loads(block.group(1))
        raw = parsed.get("citations") if isinstance(parsed, dict) else None
        if isinstance(raw, list):
            candidates = [c for c in raw if isinstance(c, dict)]
    except (ValueError, TypeError):
        candidates = []
    return text, candidates


def _chunks_by_source(retrieved: list[RetrievedChunk]) -> dict[str, str]:
    joined: dict[str, list[str]] = {}
    for chunk in retrieved:
        joined.setdefault(chunk.source_id, []).append(chunk.text)
    return {sid: "\n".join(texts) for sid, texts in joined.items()}


def finalize(
    content: str, retrieved: list[RetrievedChunk], allowed_source_ids: set[str],
) -> CitationResult:
    content, candidates = parse_model_output(content)
    total = len(candidates)
    texts_by_source = _chunks_by_source(retrieved)
    by_source_chunk: dict[str, RetrievedChunk] = {}
    for chunk in retrieved:
        by_source_chunk.setdefault(chunk.source_id, chunk)

    new_n: dict[int, int] = {}
    valid: list[tuple[int, dict, RetrievedChunk]] = []
    nxt = 1
    for cand in candidates:
        try:
            orig_n = int(cand.get("n"))
        except (TypeError, ValueError):
            orig_n = 0
        source_id = str(cand.get("source_id") or "")
        quote = str(cand.get("quote") or "").strip()
        if not _is_valid_quote(quote):
            continue
        if source_id not in allowed_source_ids or source_id not in texts_by_source:
            continue
        norm_quote = normalize_arabic(quote)
        if not norm_quote or norm_quote not in normalize_arabic(texts_by_source[source_id]):
            continue
        chunk = by_source_chunk.get(source_id)
        if chunk is None:
            continue
        new_n[orig_n] = nxt
        valid.append((orig_n, cand, chunk))
        nxt += 1

    def _replace(m: re.Match) -> str:
        n = int(m.group(1))
        return f"[[{new_n[n]}]]" if n in new_n else ""

    content = _MARKER.sub(_replace, content)
    content = _ORPHAN.sub("", content).strip()

    citations: list[dict] = []
    for orig_n, cand, chunk in valid:
        arab, terjemahan = split_arabic(texts_by_source[chunk.source_id])
        if not arab and _ARABIC_CHARS.search(cand.get("quote", "")):
            arab = cand["quote"]
        citations.append(
            {
                "n": new_n[orig_n],
                "source_id": chunk.source_id,
                "kitab": chunk.kitab,
                "ref": cand.get("ref") or chunk.ref or "",
                "arab": arab,
                "terjemahan": terjemahan,
                "quote": cand.get("quote", ""),
                "verified": True,
            }
        )

    return CitationResult(content=content, citations=citations, total=total, valid=len(citations))


def _is_valid_quote(quote: str) -> bool:
    if not quote:
        return False
    arab_words = len(
        [w for w in re.split(r"\s+", quote) if w and _ARABIC_CHARS.search(w)]
    )
    if arab_words >= MIN_ARABIC_WORDS:
        return True
    words = len([w for w in re.split(r"\s+", quote) if w])
    return words >= MIN_TRANSLATION_WORDS