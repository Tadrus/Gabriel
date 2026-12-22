"""Rujukan routes: ``POST /api/rujukan/search`` (guests allowed)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import deps
from app.db import get_db
from app.rujukan import service
from app.services import Services, get_services

router = APIRouter(prefix="/api")


class RujukanRequest(BaseModel):
    query: str


@router.post("/rujukan/search")
def rujukan_search(
    body: RujukanRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    services: Services = Depends(get_services),
) -> dict:
    principal = deps.ensure_anon_principal(request, db)
    if principal.is_anon:
        deps.attach_anon_cookie(response, request)
    return service.rujukan_search(db, services, principal, body.query)