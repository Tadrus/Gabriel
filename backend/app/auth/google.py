"""Google OIDC: auth URL, token exchange + id_token verification, signed state.

The OAuth ``state`` and PKCE verifier travel in a signed cookie
(``gabriel_oauth_state``): HMAC-SHA256 keyed by ``app_secret``, base64url
payload, 10-minute expiry. ``unsign_state`` returns None on any tampering,
expiry or malformed input.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.parse

import httpx

from app.config import Settings
from app.errors import ApiError

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")

STATE_TTL_SECONDS = 600


def build_auth_url(settings: Settings, state: str, code_verifier: str) -> str:
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": _sha256_b64(code_verifier),
        "code_challenge_method": "S256",
    }
    return GOOGLE_AUTH_URL + "?" + urllib.parse.urlencode(params)


def _sha256_b64(value: str) -> str:
    digest = hashlib.sha256(value.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def sign_state(settings: Settings, payload: dict) -> str:
    payload = dict(payload)
    payload.setdefault("exp", int(time.time()) + STATE_TTL_SECONDS)
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(
        settings.app_secret.encode(), body.encode(), hashlib.sha256
    ).hexdigest()
    return f"{body}.{sig}"


def unsign_state(settings: Settings, value: str) -> dict | None:
    if not value or "." not in value:
        return None
    body, sig = value.rsplit(".", 1)
    expected = hmac.new(
        settings.app_secret.encode(), body.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64decode(body).decode())
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def exchange_and_verify(settings: Settings, code: str, code_verifier: str) -> dict:
    """Exchange the authorization code and return verified user claims.

    Returns ``{"sub", "email", "email_verified", "name"}``. Raises on network
    failure, a bad token exchange, or a signature/audience/issuer failure.
    """
    resp = httpx.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "code": code,
            "code_verifier": code_verifier,
            "grant_type": "authorization_code",
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    id_token = resp.json()["id_token"]
    claims = _verify_id_token(settings, id_token)
    return {
        "sub": claims["sub"],
        "email": claims.get("email", ""),
        "email_verified": bool(claims.get("email_verified", False)),
        "name": claims.get("name", ""),
    }


def _verify_id_token(settings: Settings, id_token: str) -> dict:
    import jwt
    from jwt import PyJWKClient

    jwks_client = PyJWKClient(GOOGLE_JWKS_URL)
    signing_key = jwks_client.get_signing_key_from_jwt(id_token)
    claims = jwt.decode(
        id_token,
        signing_key.key,
        algorithms=["RS256"],
        audience=settings.google_client_id,
        options={"verify_exp": True},
    )
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise ApiError("invalid_token", 401)
    return claims