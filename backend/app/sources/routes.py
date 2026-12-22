"""Sources routes: read-only, allowlist-only view of a kitab source.

Only source ids present in ``settings.pesan_allowlist`` are ever served; any
other id is a 404 (fail closed, never leaking whether an id exists).
"""
from __future__ import annotations

import textwrap

from fastapi import APIRouter, Depends, Request

from app.calendar_routes import require_principal
from app.db import get_db
from app.errors import ApiError
from app.on_client import ONError
from app.services import Services, get_services

router = APIRouter()

_SNIPPET_WIDTH = 600


def _snippets(content: str) -> list[str]:
    return [s for s in textwrap.wrap(content, _SNIPPET_WIDTH) if s]


@router.get("/api/sources/{source_id}")
def get_source(
    source_id: str, request: Request, db=Depends(get_db),
    services: Services = Depends(get_services),
) -> dict:
    require_principal(request, db)
    settings = services.settings
    if source_id not in settings.allowlist:
        raise ApiError("not_found", 404)
    try:
        sources = services.on.list_sources(
            notebook_id=settings.pesan_notebook_id, limit=100
        )
    except ONError:
        raise ApiError("on_unavailable", 503)
    match = next((s for s in sources if str(s.get("id")) == source_id), None)
    if match is None:
        raise ApiError("not_found", 404)
    result = {
        "source_id": source_id,
        "kitab": settings.allowlist[source_id],
        "title": match.get("title") or "",
        "snippets": _snippets(match.get("content") or ""),
    }
    for key in ("description", "url"):
        if match.get(key):
            result[key] = match[key]
    return result