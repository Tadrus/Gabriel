"""Quota state, reservation and settlement (cost-based, USD).

Rules: weekly window Monday 00:00 WIB .. now; daily window today 00:00 WIB ..
now; used = SUM(cost_usd) of usage_events in the window for the principal.
Reserve takes a transaction-scoped advisory lock keyed by principal, checks
headroom, inserts a ``reserved`` row and COMMITs before returning.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select, text

from app.config import PLAN_ROLLOVER_MAX_IDR, USD_IDR_RATE
from app.errors import ApiError
from app.models import Subscription, UsageEvent
from app.pricing import plan_weekly_usd, q6


def _now_utc(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


def _wib_midnight(d: date) -> datetime:
    from app.calendar_rules import TZ

    return datetime(d.year, d.month, d.day, tzinfo=TZ)


def week_bounds(now: datetime) -> tuple[datetime, datetime]:
    """[Monday 00:00 WIB .. next Monday 00:00 WIB), aware UTC."""
    from app.calendar_rules import TZ

    local = now.astimezone(TZ)
    monday = _wib_midnight(local.date() - timedelta(days=local.weekday()))
    return monday.astimezone(UTC), (monday + timedelta(days=7)).astimezone(UTC)


def prev_week_bounds(now: datetime) -> tuple[datetime, datetime]:
    start, end = week_bounds(now)
    return start - timedelta(days=7), end - timedelta(days=7)


def day_bounds(now: datetime) -> tuple[datetime, datetime]:
    from app.calendar_rules import TZ

    local = now.astimezone(TZ)
    start = _wib_midnight(local.date())
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)


def _principal_col(user_id: uuid.UUID | None) -> tuple:
    return UsageEvent.user_id if user_id is not None else UsageEvent.anon_id


def _sum_usage(
    db, principal: uuid.UUID, start: datetime, end: datetime, user_id: bool
) -> Decimal:
    col = UsageEvent.user_id if user_id else UsageEvent.anon_id
    value = db.scalar(
        select(func.coalesce(func.sum(UsageEvent.cost_usd), 0)).where(
            col == principal,
            UsageEvent.created_at >= start,
            UsageEvent.created_at < end,
        )
    )
    return Decimal(value)


@dataclass
class QuotaState:
    plan: str
    base_limit_usd: Decimal
    rollover_usd: Decimal
    limit_usd: Decimal
    weekly_used_usd: Decimal
    daily_limit_usd: Decimal
    daily_used_usd: Decimal
    daily_reset_at: datetime
    weekly_reset_at: datetime
    subscription_active: bool
    subscription_tier: str | None
    subscription_period_end: datetime | None

    @property
    def remaining_daily_usd(self) -> Decimal:
        return max(self.daily_limit_usd - self.daily_used_usd, Decimal(0))

    @property
    def remaining_weekly_usd(self) -> Decimal:
        return max(self.limit_usd - self.weekly_used_usd, Decimal(0))

    @property
    def remaining_usd(self) -> Decimal:
        return min(self.remaining_daily_usd, self.remaining_weekly_usd)

    def blocking_window(self, estimate_usd: Decimal) -> str | None:
        if estimate_usd <= self.remaining_usd:
            return None
        daily_blocked = estimate_usd > self.remaining_daily_usd
        weekly_blocked = estimate_usd > self.remaining_weekly_usd
        if daily_blocked and weekly_blocked:
            return "weekly"
        if daily_blocked:
            return "daily"
        return "weekly"

    @staticmethod
    def _remaining_pct(limit: Decimal, used: Decimal) -> int:
        if limit <= 0:
            return 0
        pct = 100 * max(limit - used, Decimal(0)) / limit
        pct = pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return max(0, min(100, int(pct)))

    def daily_api(self) -> dict:
        return {
            "remaining_pct": self._remaining_pct(
                self.daily_limit_usd, self.daily_used_usd
            ),
            "reset_at": self.daily_reset_at.isoformat(),
        }

    def weekly_api(self) -> dict:
        return {
            "remaining_pct": self._remaining_pct(self.limit_usd, self.weekly_used_usd),
            "reset_at": self.weekly_reset_at.isoformat(),
            "rollover_usd": float(self.rollover_usd),
            "base_limit_usd": float(self.base_limit_usd),
            "limit_usd": float(self.limit_usd),
            "used_usd": float(self.weekly_used_usd),
        }

    def to_api(self) -> dict:
        return {
            "plan": self.plan,
            "daily": self.daily_api(),
            "weekly": self.weekly_api(),
            "subscription": {
                "active": self.subscription_active,
                "tier": self.subscription_tier,
                "period_end": (
                    self.subscription_period_end.isoformat()
                    if self.subscription_period_end is not None
                    else None
                ),
            },
        }

    def to_anon(self) -> dict:
        return {
            "daily": self.daily_api(),
            "weekly": {"remaining_pct": self.weekly_api()["remaining_pct"], "reset_at": self.weekly_reset_at.isoformat()},
        }


def current_plan(db, user_id: uuid.UUID | None, now: datetime | None = None) -> str:
    now = _now_utc(now)
    if user_id is None:
        return "anon"
    sub = db.get(Subscription, user_id)
    if sub is None or sub.status != "active":
        return "free"
    if sub.period_end <= now:
        # lazily flip to expired; committed by the enclosing transaction
        sub.status = "expired"
        return "free"
    return sub.tier


def quota_state(
    db, *, user_id: uuid.UUID | None = None, anon_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> QuotaState:
    now = _now_utc(now)
    principal = user_id if user_id is not None else anon_id
    plan = current_plan(db, user_id, now)
    base = plan_weekly_usd(plan)
    ws, we = week_bounds(now)
    ds, de = day_bounds(now)
    if principal is not None:
        weekly_used = _sum_usage(db, principal, ws, we, user_id=user_id is not None)
        daily_used = _sum_usage(db, principal, ds, de, user_id=user_id is not None)
    else:
        weekly_used = Decimal(0)
        daily_used = Decimal(0)

    sub = db.get(Subscription, user_id) if user_id is not None else None
    active = sub is not None and sub.status == "active" and sub.period_end > now
    period_end = sub.period_end if sub is not None else None
    tier = sub.tier if sub is not None else None

    rollover = Decimal(0)
    if plan in ("basic", "plus") and active and sub is not None:
        pw_start, pw_end = prev_week_bounds(now)
        if sub.period_start <= pw_start and sub.tier == plan:
            prev_used = _sum_usage(db, principal, pw_start, pw_end, user_id=user_id is not None)
            rollover = min(max(base - prev_used, Decimal(0)), base)
    limit = base + rollover
    daily_limit = q6(limit * Decimal("0.5"))
    return QuotaState(
        plan=plan,
        base_limit_usd=base,
        rollover_usd=rollover,
        limit_usd=limit,
        weekly_used_usd=weekly_used,
        daily_limit_usd=daily_limit,
        daily_used_usd=daily_used,
        daily_reset_at=de,
        weekly_reset_at=we,
        subscription_active=active,
        subscription_tier=tier,
        subscription_period_end=period_end,
    )


def _raise_blocked(state: QuotaState, estimate_usd: Decimal, user_id: uuid.UUID | None) -> None:
    block = state.blocking_window(estimate_usd)
    if block is None:
        return
    reset = state.daily_reset_at if block == "daily" else state.weekly_reset_at
    extra = {"window": block, "reset_at": reset.isoformat()}
    if user_id is None:
        extra["login_required"] = True
    code = "quota_exhausted" if user_id is not None else "anon_limit"
    raise ApiError(code, 429, **extra)


def ensure_headroom(
    db, *, user_id: uuid.UUID | None = None, anon_id: uuid.UUID | None = None,
    estimate_usd: Decimal, now: datetime | None = None,
) -> None:
    state = quota_state(db, user_id=user_id, anon_id=anon_id, now=now)
    _raise_blocked(state, estimate_usd, user_id)


def reserve(
    db, *, user_id: uuid.UUID | None = None, anon_id: uuid.UUID | None = None,
    model: str, kind: str, estimate_usd: Decimal, session_id=None, message_id=None,
    input_tokens: int = 0, cached_tokens: int = 0, output_tokens: int = 0,
    images: int = 0, now: datetime | None = None,
) -> int:
    now = _now_utc(now)
    principal = user_id if user_id is not None else anon_id
    if principal is None:
        raise ApiError("login_required", 401)
    key = "quota:" + str(principal)
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": key})
    state = quota_state(db, user_id=user_id, anon_id=anon_id, now=now)
    _raise_blocked(state, estimate_usd, user_id)
    ev = UsageEvent(
        user_id=user_id,
        anon_id=anon_id,
        session_id=session_id,
        message_id=message_id,
        model=model,
        kind=kind,
        input_tokens=input_tokens,
        cached_tokens=cached_tokens,
        output_tokens=output_tokens,
        images=images,
        cost_usd=q6(estimate_usd),
        usd_idr_rate=Decimal(USD_IDR_RATE),
        status="reserved",
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev.id


def settle(
    db, event_id: int, *, input_tokens: int, cached_tokens: int, output_tokens: int,
    cost_usd: Decimal, images: int = 0, model: str | None = None,
) -> None:
    ev = db.get(UsageEvent, event_id)
    if ev is None:
        return
    ev.status = "settled"
    ev.input_tokens = input_tokens
    ev.cached_tokens = cached_tokens
    ev.output_tokens = output_tokens
    ev.cost_usd = q6(cost_usd)
    ev.images = images
    if model is not None:
        ev.model = model
    db.commit()


def release(db, event_id: int) -> None:
    ev = db.get(UsageEvent, event_id)
    if ev is None:
        return
    db.delete(ev)
    db.commit()


def charge(
    db, *, user_id: uuid.UUID | None = None, anon_id: uuid.UUID | None = None,
    model: str, kind: str, cost_usd: Decimal, input_tokens: int = 0,
    cached_tokens: int = 0, output_tokens: int = 0, images: int = 0,
    session_id=None, message_id=None,
) -> int:
    event_id = reserve(
        db, user_id=user_id, anon_id=anon_id, model=model, kind=kind,
        estimate_usd=cost_usd, session_id=session_id, message_id=message_id,
        input_tokens=input_tokens, cached_tokens=cached_tokens,
        output_tokens=output_tokens, images=images,
    )
    settle(
        db, event_id, input_tokens=input_tokens, cached_tokens=cached_tokens,
        output_tokens=output_tokens, cost_usd=cost_usd, images=images, model=model,
    )
    return event_id