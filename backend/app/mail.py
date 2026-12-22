"""Mailer protocol and SMTP implementation.

Only ``app/mail_templates.py`` and callers that render a template talk to a
``Mailer``. Tests use ``tests.fakes.FakeMailer``; production uses
``SmtpMailer`` (smtplib STARTTLS, login when configured, ``send_message``).
"""
from __future__ import annotations

import smtplib
from email.mime.text import MIMEText
from typing import Protocol

from app.config import Settings


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class SmtpMailer:
    """Send plain-text email over SMTP with STARTTLS.

    ``smtp_user``/``smtp_password`` are optional: when unset we skip the
    LOGIN command (useful for relay-only setups). Raises on any SMTP failure.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, to: str, subject: str, body: str) -> None:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = self.settings.mail_from
        msg["To"] = to
        with smtplib.SMTP(
            self.settings.smtp_host, self.settings.smtp_port, timeout=15
        ) as server:
            server.starttls()
            if self.settings.smtp_user:
                server.login(self.settings.smtp_user, self.settings.smtp_password)
            server.send_message(msg)