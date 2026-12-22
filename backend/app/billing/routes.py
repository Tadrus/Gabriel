"""Billing routes: checkout, donate, iPaymu callback, history, pledge.

Behavior pinned by the backend contract (section 15) and plan section 11.5.3:
subscriptions cost 25000/49000 with BUYER fee, donations are 1000..5000000 IDR
with MERCHANT fee and a per-IP in-memory 10/hour limit, and the callback is an
idempotent HMAC-verified webhook that upserts the single subscription row per
user and sends the donation thank-you email exactly once.
"""
from __future__ import annotations

import json
import uuid
from collections import deque
from datetime import UTC, datetime, timedelta
from threading import Lock

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.auth import deps
from app.auth.magic_link import is_valid_email, normalize_email
from app.config import (
    DONATION_MAX_IDR,
    DONATION_MIN_IDR,
    LOCALES,
    PLEDGE_TEXT,
    SUBSCRIPTION_PRICE_IDR,
)
from app.db import get_db
from app.errors import ApiError
from app.mail_templates import render as render_mail
from app.models import Payment, Subscription, User
from app.services import get_services

router = APIRouter(prefix="/api/billing")

_COOKIE_LANG = "gabriel_lang"
_DONATE_MAX_PER_HOUR = 10
_DONATE_WINDOW_SECONDS = 3600

_donate_hits: dict[str, deque[float]] = {}
_donate_lock = Lock()


class CheckoutBody(BaseModel):
    kind: str = "subscription"
    tier: str = Field(..., pattern="^(basic|plus)$")


class DonateBody(BaseModel):
    amount_idr: int
    donor_email: str
    donor_message: str | None = None


def _check_donate_rate(ip: str) -> None:
    """Enforce the in-memory 10-per-hour per-IP donate limit (``rate_limited``)."""
    now = datetime.now(UTC).timestamp()
    window_start = now - _DONATE_WINDOW_SECONDS
    with _donate_lock:
        hits = _donate_hits.setdefault(ip, deque())
        while hits and hits[0] < window_start:
            hits.popleft()
        if len(hits) >= _DONATE_MAX_PER_HOUR:
            reset_at = datetime.fromtimestamp(
                hits[0] + _DONATE_WINDOW_SECONDS, tz=UTC
            ).isoformat()
            raise ApiError("rate_limited", 429, reset_at=reset_at)
        hits.append(now)


def _payment_dict(p: Payment) -> dict:
    return {
        "id": str(p.id),
        "kind": p.kind,
        "tier": p.tier,
        "amount_idr": p.amount_idr,
        "fee_idr": p.fee_idr,
        "status": p.status,
        "paid_at": p.paid_at.isoformat() if p.paid_at is not None else None,
        "created_at": p.created_at.isoformat(),
    }


@router.post("/checkout")
def checkout(
    body: CheckoutBody, request: Request, db: Session = Depends(get_db)
) -> dict:
    user_id = deps.get_principal(request, db).require_user()
    user = db.get(User, user_id)
    amount = SUBSCRIPTION_PRICE_IDR.get(body.tier)
    if amount is None:
        raise ApiError("invalid_request", 422)
    settings = get_services(request).settings

    payment = Payment(
        user_id=user_id,
        kind="subscription",
        tier=body.tier,
        amount_idr=amount,
        donor_email=None,
        donor_message=None,
        locale=user.locale if user is not None else "id",
        fee_direction="BUYER",
        provider="ipaymu",
        status="pending",
    )
    db.add(payment)
    db.flush()

    reference_id = str(uuid.uuid4())
    link = get_services(request).payments.create_payment(
        kind="subscription",
        tier=body.tier,
        amount_idr=amount,
        buyer_name=user.email if user is not None else "",
        buyer_email=user.email if user is not None else "",
        fee_direction="BUYER",
        reference_id=reference_id,
        notify_url=settings.public_base_url + "/api/billing/ipaymu/callback",
        return_url=settings.public_base_url + "/app/langganan",
    )
    payment.provider_ref = link.provider_ref
    payment.provider_payload = {"reference_id": reference_id, "pay_url": link.pay_url}
    db.commit()
    return {"payment_id": str(payment.id), "pay_url": link.pay_url}


@router.post("/donate")
def donate(body: DonateBody, request: Request, db: Session = Depends(get_db)) -> dict:
    ip = request.client.host if request.client else ""
    _check_donate_rate(ip)

    if body.amount_idr > DONATION_MAX_IDR:
        raise ApiError("amount_too_large", 422)
    if body.amount_idr < DONATION_MIN_IDR:
        raise ApiError("invalid_request", 422)
    email = normalize_email(body.donor_email)
    if not is_valid_email(email):
        raise ApiError("invalid_request", 422)
    message = (body.donor_message or "").strip()
    if len(message) > 500:
        raise ApiError("invalid_request", 422)

    locale = request.cookies.get(_COOKIE_LANG) or "id"
    if locale not in LOCALES:
        locale = "id"
    settings = get_services(request).settings

    payment = Payment(
        user_id=None,
        kind="donation",
        tier=None,
        amount_idr=body.amount_idr,
        donor_email=email,
        donor_message=message or None,
        locale=locale,
        fee_direction="MERCHANT",
        provider="ipaymu",
        status="pending",
    )
    db.add(payment)
    db.flush()

    reference_id = str(uuid.uuid4())
    link = get_services(request).payments.create_payment(
        kind="donation",
        tier=None,
        amount_idr=body.amount_idr,
        buyer_name=email,
        buyer_email=email,
        fee_direction="MERCHANT",
        reference_id=reference_id,
        notify_url=settings.public_base_url + "/api/billing/ipaymu/callback",
        return_url=settings.public_base_url + "/donasi",
    )
    payment.provider_ref = link.provider_ref
    payment.provider_payload = {"reference_id": reference_id, "pay_url": link.pay_url}
    db.commit()
    return {"payment_id": str(payment.id), "pay_url": link.pay_url}


def _is_paid(payload: dict) -> bool:
    status = str(payload.get("status") or payload.get("status_code") or "").lower()
    return bool(payload.get("paid_off")) or status in (
        "berhasil",
        "paid",
        "success",
        "completed",
        "settlement",
    )


def _find_reference(payload: dict) -> str | None:
    for key in ("reference_id", "referenceId", "refId"):
        value = payload.get(key)
        if value:
            return str(value)
    return None


@router.post("/ipaymu/callback")
async def ipaymu_callback(request: Request, db: Session = Depends(get_db)) -> dict:
    raw = await request.body()
    payments = get_services(request).payments
    if not payments.verify_callback(request.headers, raw):
        raise ApiError("invalid_request", 403)

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"ok": True}

    ref = _find_reference(payload)
    if ref is None:
        return {"ok": True}
    payment = db.scalar(
        select(Payment).where(Payment.provider_ref == ref).with_for_update()
    )
    if payment is None:
        return {"ok": True}  # unknown reference -> no-op

    if payment.status == "paid":
        return {"ok": True}  # idempotent

    if not _is_paid(payload):
        return {"ok": True}

    now = datetime.now(UTC)
    payment.status = "paid"
    payment.paid_at = now
    payment.fee_idr = int(payload.get("fee") or 0)
    trx_id = payload.get("trx_id")
    if trx_id:
        payment.provider_ref = str(trx_id)
    payment.provider_payload = payload

    if payment.kind == "subscription" and payment.user_id is not None:
        sub = db.get(Subscription, payment.user_id)
        if sub is None:
            sub = Subscription(user_id=payment.user_id)
            db.add(sub)
        active = sub.status == "active" and sub.period_end > now
        if active:
            # extend from the old period_end; upgrade keeps period_start
            sub.period_end = sub.period_end + timedelta(days=30)
        else:
            sub.period_start = now
            sub.period_end = now + timedelta(days=30)
        sub.tier = payment.tier
        sub.status = "active"
        sub.payment_id = payment.id
    elif payment.kind == "donation":
        subject, body = render_mail(
            "donasi", payment.locale,
            amount=payment.amount_idr, email=payment.donor_email,
        )
        try:
            get_services(request).mailer.send(payment.donor_email, subject, body)
        except Exception:
            pass  # thank-you is best-effort; never fail the webhook

    db.commit()
    return {"ok": True}


@router.get("/history")
def history(request: Request, db: Session = Depends(get_db)) -> list:
    user_id = deps.get_principal(request, db).require_user()
    user = db.get(User, user_id)
    email = user.email if user is not None else None
    rows = db.scalars(
        select(Payment)
        .where(
            or_(
                Payment.user_id == user_id,
                and_(Payment.kind == "donation", Payment.donor_email == email),
            )
        )
        .order_by(Payment.created_at.desc())
    ).all()
    return [_payment_dict(p) for p in rows]


@router.get("/pledge")
def pledge() -> dict:
    return {"text": PLEDGE_TEXT}