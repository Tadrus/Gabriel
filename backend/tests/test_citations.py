"""Citation contract unit tests (plan section 8, contract 17).

Pure functions — no network, no DB. Covers verbatim/harakat-insensitive
validation, fabricated-quote rejection, allowlist scoping, marker
removal/renumbering, orphan stripping, and the parser/ref/split helpers.
"""
from __future__ import annotations

import json
import re

import pytest

from app.agent.citations import (
    RetrievedChunk,
    extract_ref,
    finalize,
    normalize_arabic,
    parse_model_output,
    split_arabic,
)

KITAB1 = "source:kitab1"
KITAB2 = "source:kitab2"
KITAB3 = "source:kitab3"

CHUNK_TEXT = (
    "يَا أَيُّهَا الَّذِينَ آمَنُوا اسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ ۚ "
    "إِنَّ اللَّهَ مَعَ الصَّابِرِينَ (S:2:153)\n\n"
    "Wahai orang-orang yang beriman, mohonlah pertolongan dengan sabar dan "
    "salat. Sesungguhnya Allah beserta orang-orang yang sabar."
)

VERBATIM = "يَا أَيُّهَا الَّذِينَ آمَنُوا اسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ"
FABRICATED = "هَذَا حَدِيثٌ مُخْتَلَقٌ لاَ أَصْلَ لَهُ مِنْ كِتَابٍ"
FABRICATED_TR = "Sesuatu yang sama sekali tidak pernah ditulis di dalam kitab mana pun."


def _chunks() -> list[RetrievedChunk]:
    return [
        RetrievedChunk(source_id=KITAB1, kitab="Al-Qur'an", ref="2:153", text=CHUNK_TEXT),
    ]


def _allowed() -> set[str]:
    return {KITAB1}


def _cite(n, source_id, quote):
    return {"n": n, "source_id": source_id, "quote": quote, "kitab": "Al-Qur'an"}


# ---------------------------------------------------------------------------
# normalize_arabic / split_arabic / extract_ref
# ---------------------------------------------------------------------------

def test_normalize_arabic_strips_diacritics_and_tatweel():
    deharakat = re.sub(r"[\u064b-\u0652\u0640]+", "", VERBATIM)
    norm = normalize_arabic(VERBATIM)
    assert norm == normalize_arabic(deharakat)
    assert "ّ" not in norm and "َ" not in norm
    assert normalize_arabic("بِسْمِ  اللَّهِ") == normalize_arabic("بسم الله")


def test_split_arabic():
    arab, rest = split_arabic(CHUNK_TEXT)
    assert arab and "يَا" in arab
    assert "Wahai" in rest
    assert len(rest) <= 1200


def test_split_arabic_rest_trimmed_to_1200():
    text = "عربي " * 500 + " kata latin"
    _, rest = split_arabic(text)
    assert len(rest) <= 1200


def test_extract_ref():
    assert extract_ref("Teks (S:2:153) penutup") == "2:153"
    assert extract_ref("hadits 1234") == "hadits 1234"
    assert extract_ref("hadith_uid 5678") == "hadits 5678"
    assert extract_ref("tidak ada penanda") == ""


def test_parse_model_output_strips_fenced_block():
    content = (
        "Jawaban dengan kutipan [[1]]\n"
        '```json\n{"citations":[{"n":1,"source_id":"source:x","quote":"q"}]}\n```'
    )
    text, candidates = parse_model_output(content)
    assert "```" not in text
    assert text.strip() == "Jawaban dengan kutipan [[1]]"
    assert candidates == [{"n": 1, "source_id": "source:x", "quote": "q"}]


def test_parse_model_output_no_block():
    text, candidates = parse_model_output("Hanya teks biasa")
    assert text == "Hanya teks biasa"
    assert candidates == []


# ---------------------------------------------------------------------------
# finalize: validity, markers, renumbering, scoping
# ---------------------------------------------------------------------------

def test_verbatim_quote_passes():
    content = f"Dalilnya: [[1]]\n{_block([_cite(1, KITAB1, VERBATIM)])}"
    result = finalize(content, _chunks(), _allowed())
    assert result.valid == 1
    assert result.total == 1
    assert result.citations[0]["n"] == 1
    assert result.citations[0]["source_id"] == KITAB1
    assert result.citations[0]["kitab"] == "Al-Qur'an"
    assert result.citations[0]["ref"] == "2:153"
    assert result.citations[0]["verified"] is True
    assert result.citations[0]["arab"]
    assert result.content == "Dalilnya: [[1]]"


def test_harakat_difference_passes():
    # quote without diacritics must match the diacritic-rich chunk text
    plain = re.sub(r"[\u064b-\u0652\u0640]+", "", VERBATIM)
    candidates = [{"n": 1, "source_id": KITAB1, "quote": plain}]
    result = finalize(_render(candidates), _chunks(), _allowed())
    assert result.valid == 1


def _block(candidates: list[dict]) -> str:
    return "```json\n" + json.dumps({"citations": candidates}) + "\n```"


def _render(candidates: list[dict]) -> str:
    markers = " ".join(f"[[{c['n']}]]" for c in candidates)
    return f"Teks {markers} {_block(candidates)}"


def test_fabricated_quote_rejected():
    candidates = [_cite(1, KITAB1, FABRICATED)]
    result = finalize(_render(candidates), _chunks(), _allowed())
    assert result.valid == 0
    assert result.citations == []
    assert result.content == "Teks"  # marker dropped


def test_fabricated_translation_rejected():
    candidates = [_cite(1, KITAB1, FABRICATED_TR)]
    result = finalize(_render(candidates), _chunks(), _allowed())
    assert result.valid == 0


def test_source_outside_allowlist_rejected():
    candidates = [_cite(1, "source:evil", VERBATIM)]
    result = finalize(_render(candidates), _chunks(), _allowed())
    assert result.valid == 0


def test_source_not_retrieved_rejected():
    # source in allowlist but not in retrieved chunks this turn
    candidates = [_cite(1, KITAB2, VERBATIM)]
    allowed = {KITAB1, KITAB2}
    result = finalize(_render(candidates), _chunks(), allowed)
    assert result.valid == 0


def test_markers_of_dropped_citations_removed():
    candidates = [
        _cite(1, KITAB1, VERBATIM),
        _cite(2, KITAB1, FABRICATED),
    ]
    content = f"Pertama [[1]] dan kedua [[2]]\n{_block(candidates)}"
    result = finalize(content, _chunks(), _allowed())
    assert result.valid == 1
    assert "[[2]]" not in result.content
    assert result.content == "Pertama [[1]] dan kedua"


def test_orphan_markers_stripped():
    content = f"Teks [[99]] dan [[xyz]] serta [[1]]\n{_block([_cite(1, KITAB1, VERBATIM)])}"
    result = finalize(content, _chunks(), _allowed())
    assert result.valid == 1
    assert "[[99]]" not in result.content
    assert "[[xyz]]" not in result.content
    assert "[[1]]" in result.content
    assert re.search(r"Teks.*dan.*serta.*\[\[1\]\]", result.content)


def test_renumbering():
    chunk = RetrievedChunk(
        source_id=KITAB1, kitab="Al-Qur'an", ref="2:153", text=CHUNK_TEXT
    )
    candidates = [
        _cite(1, KITAB1, FABRICATED),   # dropped
        _cite(2, KITAB1, VERBATIM),     # becomes 1
        _cite(5, KITAB1, VERBATIM),     # becomes 2
    ]
    content = f"A [[1]] B [[2]] C [[5]] D\n{_block(candidates)}"
    result = finalize(content, [chunk], {KITAB1})
    assert result.total == 3
    assert result.valid == 2
    assert "[[1]]" in result.content and "[[2]]" in result.content
    assert re.search(r"A.*B.*\[\[1\]\].*C.*\[\[2\]\].*D", result.content)
    assert [c["n"] for c in result.citations] == [1, 2]


def test_citation_arab_falls_back_to_quote():
    chunk = RetrievedChunk(
        source_id=KITAB1, kitab="Al-Qur'an", ref="2:153", text=VERBATIM  # arabic only
    )
    candidates = [_cite(1, KITAB1, VERBATIM)]
    result = finalize(_render(candidates), [chunk], {KITAB1})
    assert result.valid == 1
    assert result.citations[0]["arab"]
    assert result.citations[0]["terjemahan"] == "" or isinstance(
        result.citations[0]["terjemahan"], str
    )


def test_short_quote_rejected_even_if_substring():
    # 3 arabic words, fewer than 8 translation words -> not a real citation
    chunk = RetrievedChunk(
        source_id=KITAB1, kitab="Al-Qur'an", ref="2:153",
        text="اسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ",
    )
    candidates = [_cite(1, KITAB1, "اسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ")]
    result = finalize(_render(candidates), [chunk], {KITAB1})
    assert result.valid == 0