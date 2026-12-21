"""Simulated bearer tokens for provider-shaped authentication.

HS256 with a shared secret is a test double. It is not Microsoft Entra ID
(which signs with RS256 and a tenant key) and it is not Supabase Auth.
Nothing in this module contacts either service.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

from auth import AuthError


ROLES = ("admin", "researcher", "contributor")


class IdentityError(Exception):
    def __init__(self, message, status=401):
        super().__init__(message)
        self.status = status


class Simulation:
    def __init__(self, provider, issuer, audience, secret):
        self.provider = provider
        self.issuer = issuer
        self.audience = audience
        self.secret = secret
        self.kind = "simulated-hs256"

    def validate(self, token, now=None):
        return validate_hs256(
            token,
            issuer=self.issuer,
            audience=self.audience,
            secret=self.secret,
            now=now,
            provider=self.provider,
        )


def load_simulation(provider):
    """Return a simulator only when the operator set every required variable."""
    if os.environ.get("HOSTED_IDENTITY_SIMULATION") != "1":
        raise AuthError(
            "%s authentication is not connected. Refusing to start. The shared development token was not enabled."
            % provider,
            503,
        )
    issuer = os.environ.get("HOSTED_IDENTITY_ISSUER") or ""
    audience = os.environ.get("HOSTED_IDENTITY_AUDIENCE") or ""
    secret = os.environ.get("HOSTED_IDENTITY_SECRET") or ""
    if not issuer or not audience or not secret:
        raise AuthError(
            "%s authentication is not connected. Simulation was requested but issuer, audience, or secret is missing. "
            "Refusing to start. The shared development token was not enabled."
            % provider,
            503,
        )
    return Simulation(provider, issuer, audience, secret)


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text):
    if not isinstance(text, str) or not text:
        raise IdentityError("token is not a signed HS256 JWT")
    pad = "=" * ((4 - len(text) % 4) % 4)
    try:
        return base64.urlsafe_b64decode(text + pad)
    except Exception as exc:
        raise IdentityError("token is not a signed HS256 JWT") from exc


def sign_hs256(payload, secret):
    """Test helper. Production IdPs are not asked to accept this signature."""
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    body = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    digest = hmac.new(secret.encode("utf-8"), ("%s.%s" % (header, body)).encode("ascii"), hashlib.sha256).digest()
    return "%s.%s.%s" % (header, body, _b64url(digest))


def validate_hs256(token, issuer, audience, secret, now=None, provider="simulated"):
    if not isinstance(token, str) or token.count(".") != 2:
        raise IdentityError("token is not a signed HS256 JWT")
    header_b64, payload_b64, signature_b64 = token.split(".")
    signing = ("%s.%s" % (header_b64, payload_b64)).encode("ascii")
    expected = hmac.new(secret.encode("utf-8"), signing, hashlib.sha256).digest()
    try:
        presented = _b64url_decode(signature_b64)
    except IdentityError:
        raise
    if not hmac.compare_digest(presented, expected):
        raise IdentityError("token signature was rejected")
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise IdentityError("token is not a signed HS256 JWT") from exc
    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise IdentityError("token algorithm is not HS256")
    if not isinstance(payload, dict):
        raise IdentityError("token payload is not an object")
    if payload.get("iss") != issuer:
        raise IdentityError("token issuer was rejected")
    aud = payload.get("aud")
    if isinstance(aud, str):
        audiences = (aud,)
    elif isinstance(aud, list):
        audiences = tuple(aud)
    else:
        audiences = ()
    if audience not in audiences:
        raise IdentityError("token audience was rejected")
    current = time.time() if now is None else now
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)):
        raise IdentityError("token has no expiration")
    if current >= exp:
        raise IdentityError("token is expired")
    nbf = payload.get("nbf")
    if nbf is not None:
        if not isinstance(nbf, (int, float)) or current < nbf:
            raise IdentityError("token is not valid yet")
    role = payload.get("role")
    if role not in ROLES:
        raise IdentityError("token role is not admin, researcher, or contributor")
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject or len(subject) > 200:
        raise IdentityError("token subject was rejected")
    username = payload.get("preferred_username") or subject
    if not isinstance(username, str) or not username:
        raise IdentityError("token subject was rejected")
    return {
        "id": subject,
        "username": username,
        "role": role,
        "via": "bearer",
        "csrf": "",
        "provider": provider,
        "token_kind": "simulated-hs256",
    }
