"""Service wiring: a plain dataclass holding the concrete dependencies.

``build_services`` lazily imports the heavy clients (ON, LLM, mailer, payments)
so that importing this module never pulls those in (tests use fakes instead).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Request

from app.config import Settings


@dataclass
class Services:
    settings: Settings
    on: Any
    llm: Any
    mailer: Any
    payments: Any


def get_services(request: Request) -> Services:
    return request.app.state.services


def build_services(settings: Settings) -> Services:
    from app.agent.llm import DeepInfraLLM
    from app.billing.ipaymu import IpaymuClient
    from app.mail import SmtpMailer
    from app.on_client import ONClient

    return Services(
        settings=settings,
        on=ONClient(
            settings.on_base_url,
            token=settings.on_token,
            timeout=settings.on_timeout_seconds,
        ),
        llm=DeepInfraLLM(settings),
        mailer=SmtpMailer(settings),
        payments=IpaymuClient(settings),
    )