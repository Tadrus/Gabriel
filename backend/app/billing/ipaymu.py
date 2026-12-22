"""iPaymu QRIS client and HMAC-SHA256 callback verification.

Behavior pinned by the backend contract (section 15) and plan section 11.5.3:
``create_payment`` builds the signed v2 payment request and returns a
``PaymentLink``; ``verify_callback`` checks the callback signature with the
account VA number as the HMAC key.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass

import httpx

from app.config import Settings
from app.errors import ApiError

#: Channels enabled in v1. iPaymu QRIS only; kept as a single constant so the
#: gateway surface is explicit and no other channel is silently activated.
IPAYMU_CHANNELS = ("qris",)


@dataclass
class PaymentLink:
    provider_ref: str
    pay_url: str
    total_idr: int


class IpaymuClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = httpx.Client(base_url=settings.ipaymu_base_url, timeout=30.0)

    def create_payment(
        self, *, kind: str, tier: str | None, amount_idr: int, buyer_name: str,
        buyer_email: str, fee_direction: str, reference_id: str,
        notify_url: str, return_url: str,
    ) -> PaymentLink:
        settings = self.settings
        va = settings.ipaymu_va
        key = settings.ipaymu_api_key
        if not va or not key:
            raise ApiError("billing_unavailable", 503)

        if kind == "subscription":
            product = [f"Langganan Gabriel {tier}"]
        else:
            product = ["Sedekah Gabriel"]

        body = {
            "account": va,
            "amount": amount_idr,
            "product": product,
            "buyerName": buyer_name,
            "buyerEmail": buyer_email,
            "notifyUrl": notify_url,
            "returnUrl": return_url,
            "feeDirection": fee_direction,
            "paymentMethod": "qris",
            "referenceId": reference_id,
            "expired": 24,
            "expiredType": "hours",
        }
        raw = json.dumps(body, separators=(",", ":")).encode("utf-8")
        md5 = hashlib.md5(raw).hexdigest()
        signature = hmac.new(
            key.encode(), f"{va}:{md5}".encode(), hashlib.sha256
        ).hexdigest()
        headers = {"va": va, "signature": signature, "Content-Type": "application/json"}

        try:
            resp = self._client.post("/payment", content=raw, headers=headers)
        except httpx.HTTPError:
            raise ApiError("billing_unavailable", 503)
        if resp.status_code >= 400:
            raise ApiError("billing_unavailable", 503)
        try:
            data = resp.json()
        except ValueError:
            raise ApiError("billing_unavailable", 503)
        pay_url = (data.get("Data") or {}).get("Url")
        if not pay_url:
            raise ApiError("billing_unavailable", 503)
        return PaymentLink(
            provider_ref=reference_id, pay_url=pay_url, total_idr=amount_idr
        )

    def verify_callback(self, headers, raw_body: bytes) -> bool:
        """Verify the callback signature with the VA number as HMAC key."""
        va = self.settings.ipaymu_va
        if not va:
            return False
        expected = hmac.new(va.encode(), raw_body, hashlib.sha256).hexdigest()
        sig = headers.get("signature") or headers.get("Signature")
        if isinstance(sig, bytes):
            sig = sig.decode()
        if not sig:
            return False
        return hmac.compare_digest(sig, expected)