"""Open Notebook client — the only module allowed to call ON over httpx.

No browser-visible module may hold the ON token; keep it here.
"""
from __future__ import annotations

import httpx

_ON_SEARCH_HEADERS = {"Content-Type": "application/json"}


class ONError(Exception):
    pass


class ONClient:
    def __init__(self, base_url: str, token: str = "", timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _headers(self) -> dict:
        headers = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(self, method: str, path: str, *, json: dict | None = None, ok_statuses: set[int] | None = None) -> httpx.Response:
        url = f"{self.base_url}{path}"
        try:
            resp = httpx.request(method, url, json=json, headers=self._headers(), timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise ONError(f"ON request failed: {exc}") from exc
        if ok_statuses and resp.status_code in ok_statuses:
            return resp
        if resp.status_code < 200 or resp.status_code >= 300:
            raise ONError(f"ON {method} {path} -> {resp.status_code}")
        return resp

    def health(self) -> bool:
        try:
            self._request("GET", "/health", ok_statuses={200})
            return True
        except ONError:
            return False

    def list_sources(self, notebook_id: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
        params = {"limit": limit, "offset": offset}
        if notebook_id:
            params["notebook_id"] = notebook_id
        resp = self._request("GET", "/api/sources")
        return self._data_list(resp)

    def _data_list(self, resp: httpx.Response) -> list[dict]:
        payload = resp.json()
        if isinstance(payload, list):
            return payload
        data = payload.get("data")
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data["items"]
        return []

    def create_notebook(self, name: str, description: str = "") -> str:
        resp = self._request("POST", "/api/notebooks", json={"name": name, "description": description})
        return self._extract_id(resp, "notebook")

    def _extract_id(self, resp: httpx.Response, prefix: str) -> str:
        payload = resp.json()
        for key in ("id", "notebook_id", "source_id"):
            if payload.get(key):
                return str(payload[key])
        if isinstance(payload.get("data"), dict):
            for key in ("id", "notebook_id", "source_id"):
                if payload["data"].get(key):
                    return str(payload["data"][key])
        raise ONError(f"ON response missing {prefix} id: {payload}")

    def create_text_source(self, notebook_id: str, title: str, content: str) -> str:
        resp = self._request(
            "POST",
            f"/api/notebooks/{notebook_id}/sources",
            json={"title": title, "content": content, "type": "text"},
        )
        return self._extract_id(resp, "source")

    def link_source(self, notebook_id: str, source_id: str) -> None:
        self._request(
            "POST",
            f"/api/notebooks/{notebook_id}/sources/{source_id}/link",
            ok_statuses={200, 201, 409},
        )

    def source_status(self, source_id: str) -> dict:
        resp = self._request("GET", f"/api/sources/{source_id}")
        payload = resp.json()
        return {"status": payload.get("status", "completed"), "error": payload.get("error")}

    def source_embedded(self, source_id: str) -> bool:
        resp = self._request("GET", f"/api/sources/{source_id}/embedded")
        payload = resp.json()
        if isinstance(payload, bool):
            return payload
        return bool(payload.get("embedded", payload.get("indexed", False)))

    def embed_source(self, source_id: str) -> None:
        self._request("POST", "/api/embed", json={"source_id": source_id})

    def delete_source(self, source_id: str) -> None:
        self._request("DELETE", f"/api/sources/{source_id}", ok_statuses={200, 204, 404})

    def search(self, query: str, type: str = "vector", limit: int = 20) -> list[dict]:
        resp = self._request(
            "POST",
            "/api/search",
            json={
                "query": query,
                "type": type,
                "limit": limit,
                "search_sources": True,
                "search_notes": False,
            },
        )
        items = self._data_list(resp)
        return [self._normalize(item) for item in items]

    @staticmethod
    def _normalize(item: dict) -> dict:
        raw = item
        item_id = str(raw.get("id") or "")
        source_id = None
        if item_id.startswith("source:"):
            source_id = item_id
        else:
            parent = raw.get("parent_id")
            if isinstance(parent, str) and parent.startswith("source:"):
                source_id = parent
        text = ONClient._extract_text(raw)
        title = raw.get("title") or ""
        similarity = raw.get("similarity")
        relevance = raw.get("relevance")
        if similarity is not None:
            score = float(similarity)
        elif relevance is not None:
            score = 1.0 / (1.0 + float(relevance))
        else:
            score = 0.0
        return {"id": item_id, "source_id": source_id, "text": text, "score": score, "title": str(title), "raw": raw}

    @staticmethod
    def _extract_text(raw: dict) -> str:
        matches = raw.get("matches")
        if isinstance(matches, list):
            parts = []
            for m in matches:
                if isinstance(m, str):
                    parts.append(m)
                elif isinstance(m, dict):
                    parts.append(str(m.get("text") or m.get("content") or ""))
            joined = "\n".join(p for p in parts if p)
            if joined:
                return joined
        for key in ("content", "snippet", "text"):
            val = raw.get(key)
            if isinstance(val, str) and val:
                return val
        return ""