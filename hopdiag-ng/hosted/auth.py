"""Local accounts for the hosted lab.

Microsoft Entra ID and Supabase Auth are not connected. This module does not
call them. A missing external provider fails closed; it does not fall back to
the shared development token.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time


ROLES = ("admin", "researcher", "contributor")


class AuthError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def hash_password(password):
    if not isinstance(password, str) or len(password) < 10:
        raise AuthError("password must be at least 10 characters")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$%s$%s" % (salt.hex(), derived.hex())


def verify_password(password, stored):
    try:
        kind, salt_hex, derived_hex = str(stored).split("$", 2)
        if kind != "scrypt":
            return False
        derived = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(derived.hex(), derived_hex)
    except Exception:
        return False


def new_secret():
    return secrets.token_urlsafe(32)


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class RateLimiter:
    def __init__(self, limit=8, window_s=300):
        self.limit = limit
        self.window_s = window_s
        self.hits = {}
        self.lock = threading.Lock()

    def allow(self, key):
        now = time.time()
        with self.lock:
            window = [stamp for stamp in self.hits.get(key, []) if now - stamp < self.window_s]
            if len(window) >= self.limit:
                self.hits[key] = window
                return False
            window.append(now)
            self.hits[key] = window
            return True

    def clear(self, key):
        with self.lock:
            self.hits.pop(key, None)


def external_provider(name):
    """Entra and Supabase are optional.

    The name alone does not enable the shared development token. A simulator
    starts only when HOSTED_IDENTITY_SIMULATION=1 and issuer, audience, and
    secret are all set. That simulator is HS256, not the real provider.
    """
    name = (name or "").strip().lower()
    if name in ("", "local", "dev-token", "token"):
        return None
    if name in ("entra", "supabase"):
        if os.environ.get("HOSTED_IDENTITY_SIMULATION") != "1":
            raise AuthError(
                "%s authentication is not connected. Refusing to start. The shared development token was not enabled."
                % name,
                503,
            )
        issuer = os.environ.get("HOSTED_IDENTITY_ISSUER") or ""
        audience = os.environ.get("HOSTED_IDENTITY_AUDIENCE") or ""
        secret = os.environ.get("HOSTED_IDENTITY_SECRET") or ""
        if not issuer or not audience or not secret:
            raise AuthError(
                "%s authentication is not connected. Simulation was requested but issuer, audience, or secret is missing. "
                "Refusing to start. The shared development token was not enabled."
                % name,
                503,
            )
        return "simulated"
    raise AuthError("unknown authentication provider %s" % name, 503)


def loopback(host):
    return host in ("127.0.0.1", "localhost", "::1")
