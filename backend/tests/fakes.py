"""Test doubles and a service-builder for the suite."""
from __future__ import annotations

import hmac
import hashlib
import tempfile

from app.config import Settings
from app.services import Services

ALLOWLIST = "source:kitab1=Al-Qur'an,source:kitab2=Sahih Bukhari,source:kitab3=Riyadus Shalihin"


class FakeON:
    def __init__(self) -> None:
        self.sources: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.links: list[tuple] = []
        self.embed_calls: list[str] = []
        self._seq = 0

    def _next(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}{self._seq}"

    def health(self) -> bool:
        self.calls.append(("health",))
        return True

    def list_sources(self, notebook_id=None, limit=100, offset=0):
        self.calls.append(("list_sources", notebook_id, limit, offset))
        return [dict(src, id=sid) for sid, src in self.sources.items()]

    def create_notebook(self, name, description=""):
        nid = self._next("notebook:new")
        self.calls.append(("create_notebook", name, description))
        return nid

    def create_text_source(self, notebook_id, title, content):
        sid = self._next("source:new")
        self.sources[sid] = {
            "title": title,
            "content": content,
            "embedded": False,
            "notebook_id": notebook_id,
        }
        self.calls.append(("create_text_source", notebook_id, title))
        return sid

    def link_source(self, notebook_id, source_id):
        self.links.append((notebook_id, source_id))
        self.calls.append(("link_source", notebook_id, source_id))

    def source_status(self, source_id):
        self.calls.append(("source_status", source_id))
        return {"status": "completed", "error": None}

    def source_embedded(self, source_id):
        self.calls.append(("source_embedded", source_id))
        return self.sources.get(source_id, {}).get("embedded", False)

    def embed_source(self, source_id):
        if source_id in self.sources:
            self.sources[source_id]["embedded"] = True
        self.embed_calls.append(source_id)
        self.calls.append(("embed_source", source_id))

    def delete_source(self, source_id):
        self.sources.pop(source_id, None)
        self.calls.append(("delete_source", source_id))

    def search(self, query, type="vector", limit=20):
        self.calls.append(("search", query, type, limit))
        words = [w.lower() for w in query.split() if w]
        hits = []
        for sid, src in self.sources.items():
            hay = (src.get("title", "") + " " + src.get("content", "")).lower()
            if any(w in hay for w in words):
                hits.append(sid)
        out = []
        for i, sid in enumerate(hits):
            if type == "vector":
                score = 0.9 - i * 0.1
            else:
                score = 1.0 / (1.0 + i)
            src = self.sources[sid]
            out.append(
                {
                    "id": sid,
                    "source_id": sid,
                    "text": src.get("content", ""),
                    "score": score,
                    "title": src.get("title", ""),
                    "raw": {"id": sid, "content": src.get("content", "")},
                }
            )
        return out[:limit]


class FakeLLM:
    def __init__(self) -> None:
        self.scripted: list = []
        self.calls: list[dict] = []

    def _result(self, model):
        from app.agent.llm import LLMResult

        return LLMResult(
            content="", tool_calls=[], model=model,
            input_tokens=100, cached_tokens=20, output_tokens=50,
        )

    def chat(self, *, model, messages, tools=None, tool_choice="auto"):
        self.calls.append(
            {"model": model, "messages": messages, "tools": tools, "tool_choice": tool_choice}
        )
        if self.scripted:
            item = self.scripted.pop(0)
            return item(self) if callable(item) else item
        return self._result(model)

    def rerank(self, query, documents):
        self.calls.append({"query": query, "documents": documents})
        return [max(0.0, 1.0 - i * 0.1) for i in range(len(documents))]


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, to, subject, body):
        self.sent.append({"to": to, "subject": subject, "body": body})


class FakePayments:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def create_payment(self, *, kind, tier, amount_idr, buyer_name, buyer_email,
                       fee_direction, reference_id, notify_url, return_url):
        from app.billing.ipaymu import PaymentLink

        return PaymentLink(
            provider_ref=reference_id,
            pay_url=f"https://pay.test/{reference_id}",
            total_idr=amount_idr,
        )

    def verify_callback(self, headers, raw_body):
        va = self.settings.ipaymu_va
        if not va:
            return False
        expected = hmac.new(va.encode(), raw_body, hashlib.sha256).hexdigest()
        sig = headers.get("signature", b"")
        if isinstance(sig, bytes):
            sig = sig.decode()
        return hmac.compare_digest(sig, expected)


def make_services(**overrides) -> Services:
    defaults = {
        "pesan_allowlist": ALLOWLIST,
        "deepinfra_api_key": "test",
        "app_secret": "test-secret",
        "public_base_url": "http://testserver",
        "uploads_dir": tempfile.mkdtemp(prefix="gabriel_uploads_"),
    }
    defaults.update(overrides)
    settings = Settings(**defaults)
    return Services(
        settings=settings,
        on=FakeON(),
        llm=FakeLLM(),
        mailer=FakeMailer(),
        payments=FakePayments(settings),
    )