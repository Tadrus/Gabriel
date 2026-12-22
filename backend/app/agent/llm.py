"""DeepInfra LLM client (chat + rerank) and the LLM result types.

The client is the only place that talks to DeepInfra. It never sends
``max_tokens`` (provider default controls output length), always parses real
usage including ``usage.prompt_tokens_details.cached_tokens``, and raises
``LLMError`` on any non-2xx or malformed response so callers can release a
quota reservation and surface ``model_error``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import httpx

from app.config import Settings


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class LLMResult:
    content: str
    tool_calls: list[ToolCall]
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    model: str


class LLMError(Exception):
    """Raised for any DeepInfra failure (network, non-2xx, malformed body)."""


class DeepInfraLLM:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.settings.deepinfra_api_key}",
            "Content-Type": "application/json",
        }

    def chat(
        self, *, model: str, messages: list[dict], tools: list[dict] | None = None,
        tool_choice: str = "auto",
    ) -> LLMResult:
        url = self.settings.deepinfra_base_url.rstrip("/") + "/chat/completions"
        body: dict = {"model": model, "messages": messages}
        if tools is not None:
            body["tools"] = tools
            body["tool_choice"] = tool_choice
        # NEVER send max_tokens: the provider default controls output length.
        try:
            resp = httpx.post(
                url, json=body, headers=self._headers(),
                timeout=self.settings.llm_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"chat request failed: {exc}") from exc
        if resp.status_code < 200 or resp.status_code >= 300:
            raise LLMError(f"chat -> {resp.status_code}")
        try:
            data = resp.json()
            message = data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("chat malformed response") from exc

        content = message.get("content") or ""
        tool_calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            fn = raw.get("function") or {}
            arguments: dict = {}
            raw_args = fn.get("arguments") or "{}"
            try:
                parsed = json.loads(raw_args)
                if isinstance(parsed, dict):
                    arguments = parsed
            except (ValueError, TypeError):
                arguments = {}  # tolerate bad JSON
            tool_calls.append(
                ToolCall(
                    id=raw.get("id") or "",
                    name=fn.get("name") or "",
                    arguments=arguments,
                )
            )

        usage = data.get("usage") or {}
        try:
            input_tokens = int(usage.get("prompt_tokens") or 0)
            details = usage.get("prompt_tokens_details") or {}
            cached_tokens = int(details.get("cached_tokens") or 0)
            output_tokens = int(usage.get("completion_tokens") or 0)
        except (TypeError, ValueError) as exc:
            raise LLMError("chat malformed usage") from exc

        return LLMResult(
            content=content,
            tool_calls=tool_calls,
            input_tokens=input_tokens,
            cached_tokens=cached_tokens,
            output_tokens=output_tokens,
            model=data.get("model") or model,
        )

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        url = (
            self.settings.deepinfra_inference_url.rstrip("/")
            + "/"
            + self.settings.rerank_model
        )
        body = {"queries": [query], "documents": documents}
        try:
            resp = httpx.post(
                url, json=body, headers=self._headers(),
                timeout=self.settings.llm_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"rerank request failed: {exc}") from exc
        if resp.status_code < 200 or resp.status_code >= 300:
            raise LLMError(f"rerank -> {resp.status_code}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise LLMError("rerank malformed response") from exc

        scores = self._extract_scores(data)
        if scores is None:
            raise LLMError("rerank malformed response")
        # one float per document, in input order; missing tail pads with 0.0
        return [float(scores[i]) if i < len(scores) else 0.0 for i in range(len(documents))]

    @staticmethod
    def _extract_scores(data: dict) -> list | None:
        if "scores" in data:
            scores = data["scores"]
            if scores and isinstance(scores[0], (list, tuple)):
                return list(scores[0])
            return list(scores)
        if isinstance(data.get("data"), list):
            items = data["data"]
            pairs = [
                (int(it.get("index", i)), it.get("relevance_score"))
                for i, it in enumerate(items)
            ]
            pairs.sort(key=lambda p: p[0])
            return [float(sc) for _, sc in pairs]
        return None