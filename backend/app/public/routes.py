"""Public transparency routes (no auth).

``GET /api/public/funds`` exposes the pledge figures: collected paid donations
and subscriptions, how much was spent on development/operations, how much was
given as charity, and what remains unspent. Pinned by the backend contract
(section 15) and plan section 11.5.4.
"""
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import FundAllocation, Payment

router = APIRouter(prefix="/api")

CATEGORY_DEV_OPS = "pengembangan_operasional"
CATEGORY_SEDEKAH = "sedekah"


@router.get("/public/funds")
def public_funds(db: Session = Depends(get_db)) -> dict:
    collected = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_idr), 0)).where(
            Payment.status == "paid"
        )
    )
    spent = db.scalar(
        select(func.coalesce(func.sum(FundAllocation.amount_idr), 0)).where(
            FundAllocation.category == CATEGORY_DEV_OPS
        )
    )
    donated = db.scalar(
        select(func.coalesce(func.sum(FundAllocation.amount_idr), 0)).where(
            FundAllocation.category == CATEGORY_SEDEKAH
        )
    )
    collected = int(collected or 0)
    spent = int(spent or 0)
    donated = int(donated or 0)
    return {
        "collected_idr": collected,
        "spent_dev_ops_idr": spent,
        "donated_idr": donated,
        "unspent_idr": collected - spent - donated,
        "updated_at": datetime.now(UTC).isoformat(),
    }