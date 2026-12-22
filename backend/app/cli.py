"""Admin CLI: ``python -m app.cli funds allocate / donor-report / allowlist``.

Behavior pinned by the backend contract (section 15) and plan section 11.5.3:
``funds allocate`` records a fund allocation under a paid-revenue budget (one
transaction, rejects future dates and over-allocation); ``donor-report`` emails
each donor their distribution report individually; ``allowlist`` prints the
PESAN_ALLOWLIST line for the Pesan notebook.

``main`` accepts an optional pre-built ``Services`` so tests can inject fakes
for the mailer/ON without touching the network.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from typing import Any

from sqlalchemy import func, select, text

from app.calendar_rules import today_wib
from app.config import get_settings
from app.db import session_scope
from app.mail_templates import render as render_mail
from app.models import FundAllocation, Payment
from app.services import Services, build_services

CATEGORIES = ("pengembangan_operasional", "sedekah")


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _funds_allocate(args) -> int:
    if args.category not in CATEGORIES:
        print("category must be one of: " + ", ".join(CATEGORIES))
        return 2
    if args.amount < 0:
        print("amount must be non-negative")
        return 2
    occurred = _parse_date(args.date)
    if occurred is None:
        print("invalid date; expected YYYY-MM-DD")
        return 2
    if occurred > today_wib():
        print("date cannot be in the future")
        return 2

    with session_scope() as db:
        # Lock all paid payment rows so concurrent allocations cannot
        # over-commit against the same collected revenue.
        db.execute(text("SELECT id FROM payments WHERE status = 'paid' FOR UPDATE"))
        collected = db.scalar(
            select(func.coalesce(func.sum(Payment.amount_idr), 0)).where(
                Payment.status == "paid"
            )
        ) or 0
        allocated = db.scalar(
            select(func.coalesce(func.sum(FundAllocation.amount_idr), 0))
        ) or 0
        if int(allocated) + args.amount > int(collected):
            print(
                f"rejected: allocating Rp{args.amount} would exceed "
                f"collected revenue Rp{int(collected)}"
            )
            return 2
        db.add(
            FundAllocation(
                category=args.category,
                amount_idr=args.amount,
                note=args.note,
                occurred_on=occurred,
            )
        )
    print(
        f"allocated Rp{args.amount} ({args.category}) on {occurred.isoformat()}"
    )
    return 0


def _funds_summary(db) -> tuple[int, int, int]:
    collected = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_idr), 0)).where(
            Payment.status == "paid"
        )
    ) or 0
    dev = db.scalar(
        select(func.coalesce(func.sum(FundAllocation.amount_idr), 0)).where(
            FundAllocation.category == "pengembangan_operasional"
        )
    ) or 0
    donated = db.scalar(
        select(func.coalesce(func.sum(FundAllocation.amount_idr), 0)).where(
            FundAllocation.category == "sedekah"
        )
    ) or 0
    return int(collected), int(dev), int(donated)


def _donor_report(services: Services) -> int:
    with session_scope() as db:
        payments = db.scalars(
            select(Payment).where(
                Payment.kind == "donation", Payment.status == "paid"
            )
        ).all()
        collected, dev, donated = _funds_summary(db)
    unspent = collected - dev - donated

    donors: list[str] = []
    seen: set[str] = set()
    for p in payments:
        email = (p.donor_email or "").strip().lower()
        if email and email not in seen:
            seen.add(email)
            donors.append(email)

    for email in donors:
        subject, body = render_mail(
            "report", "id",
            collected=collected, unspent=unspent,
            dev=dev, donated=donated,
            details=(
                f"Sedekah Rp{donated}, pengembangan & operasional Rp{dev}."
            ),
        )
        services.mailer.send(email, subject, body)
    print(f"sent report to {len(donors)} donor(s)")
    return 0


def _allowlist(services: Services) -> int:
    settings = services.settings
    sources = services.on.list_sources(
        notebook_id=settings.pesan_notebook_id, limit=100
    )
    sources.sort(key=lambda s: (s.get("title") or ""))
    prefixes = {f"{n:02d}" for n in range(1, 16)}

    chosen: list[dict] = []
    for src in sources:
        title = src.get("title") or ""
        if title[:2] in prefixes:
            chosen.append(src)
        if len(chosen) >= 15:
            break
    if len(chosen) < 15:
        used = {s.get("id") for s in chosen}
        for src in sources:
            if src.get("id") not in used:
                chosen.append(src)
            if len(chosen) >= 15:
                break

    parts = [f"{s.get('id')}={s.get('title')}" for s in chosen[:15]]
    print("PESAN_ALLOWLIST=" + ",".join(parts))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    funds = sub.add_parser("funds")
    funds_sub = funds.add_subparsers(dest="action", required=True)
    allocate = funds_sub.add_parser("allocate")
    allocate.add_argument("--category", required=True)
    allocate.add_argument("--amount", required=True, type=int)
    allocate.add_argument("--note", required=True)
    allocate.add_argument("--date", required=True)

    sub.add_parser("donor-report")
    sub.add_parser("allowlist")
    return parser


def main(argv: list[str] | None = None, services: Services | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if services is None:
        services = build_services(get_settings())
    if args.command == "funds":
        return _funds_allocate(args)
    if args.command == "donor-report":
        return _donor_report(services)
    if args.command == "allowlist":
        return _allowlist(services)
    return 2


if __name__ == "__main__":
    sys.exit(main())