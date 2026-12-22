"""USD cost math (money stays in Decimal)."""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from app.config import PLAN_WEEKLY_IDR, PRICES_USD_PER_1M, USD_IDR_RATE


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def q6(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def _millions(value: int) -> Decimal:
    return Decimal(value) / Decimal(1_000_000)


def llm_cost_usd(
    kind: str, input_tokens: int, cached_tokens: int, output_tokens: int
) -> Decimal:
    prices = PRICES_USD_PER_1M[kind]
    uncached = max(0, input_tokens - cached_tokens)
    cost = (
        uncached * Decimal(prices["in"])
        + cached_tokens * Decimal(prices["cached"])
        + output_tokens * Decimal(prices["out"])
    ) * _millions(1)
    return q6(cost)


def embed_cost_usd(tokens: int) -> Decimal:
    return q6(tokens * Decimal(PRICES_USD_PER_1M["embed"]) * _millions(1))


def rerank_cost_usd(tokens: int) -> Decimal:
    return q6(tokens * Decimal(PRICES_USD_PER_1M["rerank"]) * _millions(1))


def idr_to_usd(idr: int | Decimal) -> Decimal:
    return Decimal(idr) / Decimal(USD_IDR_RATE)


def plan_weekly_usd(plan: str) -> Decimal:
    return idr_to_usd(PLAN_WEEKLY_IDR[plan])