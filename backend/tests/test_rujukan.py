"""Rujukan search tests: allowlist, rerank, quota gating, summary, rate limit."""
from __future__ import annotations

from decimal import Decimal

from app.agent.llm import LLMError
from app.models import UsageEvent
from tests.helpers import auth_cookies, create_session_token, create_user, fake_result

_ALLOWED = ["source:kitab1", "source:kitab2", "source:kitab3"]


def _doc(seed, size=400):
    base = f"Kata kata tentang {seed} dan ketabahan dalam menjalani kehidupan "
    reps = max(1, size // len(base)) + 1
    return (base * reps)[:size]


def _seed(on, size=400):
    for i, sid in enumerate(_ALLOWED):
        on.sources[sid] = {
            "title": f"Kitab {i + 1}",
            "content": _doc("sabar", size),
            "embedded": True,
            "notebook_id": "nb",
        }


def _user(client, db):
    user = create_user(db)
    token = create_session_token(db, user)
    return user, auth_cookies(token)


def _chat_calls(llm):
    return [c for c in llm.calls if "messages" in c]


# --------------------------------------------------------------------------- #
# retrieval + filtering
# --------------------------------------------------------------------------- #
def test_results_only_from_allowlist(client, db, on, llm):
    _seed(on)
    on.sources["source:outside"] = {
        "title": "Luar", "content": "sabar di luar allowlist", "embedded": True, "notebook_id": "nb",
    }
    user, cookies = _user(client, db)
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [res["source_id"] for res in body["results"]]
    assert set(ids) <= set(_ALLOWED)
    assert "source:outside" not in ids


def test_source_insight_dropped(client, db, on, llm):
    _seed(on)
    user, cookies = _user(client, db)
    orig = on.search

    def fake_search(query, type="vector", limit=20):
        items = orig(query, type=type, limit=limit)
        items.append({
            "id": "note:x", "source_id": None, "text": "insight", "score": 0.0,
            "title": "", "raw": {},
        })
        return items

    on.search = fake_search
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    assert r.status_code == 200, r.text
    for res in r.json()["results"]:
        assert res["source_id"] is not None
        assert "embed_status" in res


def test_embed_status_field_present(client, db, on, llm):
    _seed(on)
    user, cookies = _user(client, db)
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    body = r.json()
    assert body["results"]
    for res in body["results"]:
        assert res["embed_status"] in ("embedded", "text")
        assert res["snippet"]
        assert res["rank"] >= 1


# --------------------------------------------------------------------------- #
# rerank
# --------------------------------------------------------------------------- #
def test_rerank_reorders_results(client, db, on, llm):
    _seed(on)
    user, cookies = _user(client, db)
    llm.rerank = lambda query, documents: [0.1, 0.5, 0.9]
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    body = r.json()
    assert body["reranked"] is True
    # candidate order is kitab1..kitab3 (insertion); rerank puts kitab3 first
    assert body["results"][0]["source_id"] == "source:kitab3"
    assert [res["source_id"] for res in body["results"]] == list(reversed(_ALLOWED))


def test_rerank_failure_keeps_on_order_reranked_false(client, db, on, llm):
    _seed(on)
    user, cookies = _user(client, db)

    def _fail(query, documents):
        raise LLMError("rerank down")

    llm.rerank = _fail
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    body = r.json()
    assert body["reranked"] is False
    assert body["results"]
    assert body["results"][0]["source_id"] == "source:kitab1"


# --------------------------------------------------------------------------- #
# quota gating
# --------------------------------------------------------------------------- #
def test_quota_exhausted_429_and_llm_not_called(client, db, on, llm):
    _seed(on)
    user, cookies = _user(client, db)
    db.add(UsageEvent(user_id=user.id, model="m", kind="chat",
                      cost_usd=Decimal("0.02027"), status="settled"))
    db.commit()
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    assert r.status_code == 429
    body = r.json()
    assert body["code"] == "quota_exhausted"
    assert body["window"] in ("daily", "weekly")
    assert "reset_at" in body
    assert not _chat_calls(llm)


def test_enough_for_search_not_summary(client, db, on, llm):
    _seed(on, size=22000)  # large docs -> rerank charge approaches the headroom estimate
    user, cookies = _user(client, db)
    # remaining ~ $0.00084: >= search headroom (~$0.0008) but below summary estimate
    db.add(UsageEvent(user_id=user.id, model="m", kind="chat",
                      cost_usd=Decimal("0.019430"), status="settled"))
    db.commit()
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["summary"] is None
    assert body["summary_unavailable"] == "quota"
    assert body["results"]
    assert not _chat_calls(llm)  # summary LLM never invoked


def test_summary_citations_outside_results_dropped(client, db, on, llm):
    _seed(on)
    user, cookies = _user(client, db)
    llm.scripted = [fake_result(content=(
        "Kesimpulan ringkas tentang sabar.[[1]]\n"
        '```json\n{"citations":[{"n":1,"source_id":"source:outside",'
        '"quote":"Kata kata yang tidak ada dalam hasil mana pun sama sekali"}]}\n```'
    ))]
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    body = r.json()
    assert body["summary_unavailable"] is None
    assert body["summary"] == "Kesimpulan ringkas tentang sabar."
    assert "[[1]]" not in body["summary"]


# --------------------------------------------------------------------------- #
# validation + rate limit
# --------------------------------------------------------------------------- #
def test_query_length_validation(client, db):
    user, cookies = _user(client, db)
    assert client.post("/api/rujukan/search", json={"query": "a"}, cookies=cookies).status_code == 422
    r = client.post("/api/rujukan/search", json={"query": "x" * 301}, cookies=cookies)
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"


def test_rate_limit_30_per_hour(client, db, on):
    user, cookies = _user(client, db)
    for _ in range(30):
        db.add(UsageEvent(user_id=user.id, model="m", kind="rerank",
                          cost_usd=Decimal("0.000001")))
    db.commit()
    r = client.post("/api/rujukan/search", json={"query": "sabar"}, cookies=cookies)
    assert r.status_code == 429
    body = r.json()
    assert body["code"] == "rate_limited"
    assert "reset_at" in body


def test_anonymous_allowed_and_cookie_attached(client, db, on):
    _seed(on)
    r = client.post("/api/rujukan/search", json={"query": "sabar"})
    assert r.status_code == 200, r.text
    assert r.json()["results"]
    set_cookies = [h.lower() for h in r.headers.get_list("set-cookie")]
    assert any(h.startswith("gabriel_anon=") for h in set_cookies)