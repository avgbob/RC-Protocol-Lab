#!/usr/bin/env python3
"""Simulated HS256 checks. No Microsoft or Supabase tenant is contacted."""

import base64
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
APP = os.path.abspath(os.path.join(HOSTED, "..", "app"))
sys.path.insert(0, HOSTED)
sys.path.insert(0, APP)

import auth  # noqa: E402
import hopdiag_log_analyze as HA  # noqa: E402
import identity  # noqa: E402
import server  # noqa: E402

fails = 0
SECRET = "test-secret-not-a-provider-key"
ISSUER = "https://sim.invalid/entra"
AUDIENCE = "protocol-lab"


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def call(port, token, method, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return res.status, json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def token(claims):
    return identity.sign_hs256(claims, SECRET)


def main():
    saved = {key: os.environ.get(key) for key in (
        "HOSTED_IDENTITY_SIMULATION", "HOSTED_IDENTITY_ISSUER", "HOSTED_IDENTITY_AUDIENCE", "HOSTED_IDENTITY_SECRET",
    )}
    os.environ.pop("HOSTED_IDENTITY_SIMULATION", None)
    try:
        auth.external_provider("entra")
        check(False, "Entra without simulation is refused")
    except auth.AuthError as exc:
        check("not connected" in str(exc) and "shared development token was not enabled" in str(exc),
              "Entra without simulation is refused")
    os.environ["HOSTED_IDENTITY_SIMULATION"] = "1"
    try:
        auth.external_provider("supabase")
        check(False, "simulation without issuer, audience, and secret is refused")
    except auth.AuthError as exc:
        check("not connected" in str(exc) and "shared development token was not enabled" in str(exc),
              "simulation without issuer, audience, and secret is refused")
    os.environ["HOSTED_IDENTITY_ISSUER"] = ISSUER
    os.environ["HOSTED_IDENTITY_AUDIENCE"] = AUDIENCE
    os.environ["HOSTED_IDENTITY_SECRET"] = SECRET
    check(auth.external_provider("entra") == "simulated", "explicit simulation is the only external start")
    now = int(time.time())
    good = {"iss": ISSUER, "aud": AUDIENCE, "sub": "acct-1", "preferred_username": "ada", "role": "contributor", "exp": now + 600}
    actor = identity.validate_hs256(token(good), ISSUER, AUDIENCE, SECRET, now=now, provider="entra")
    check(actor["id"] == "acct-1" and actor["role"] == "contributor" and actor["token_kind"] == "simulated-hs256",
          "a valid simulated token maps the subject and role")
    for label, claims in (
        ("wrong issuer", dict(good, iss="https://other.invalid")),
        ("wrong audience", dict(good, aud="other-app")),
        ("expired", dict(good, exp=now - 10)),
        ("not yet valid", dict(good, nbf=now + 60)),
        ("unknown role", dict(good, role="owner")),
    ):
        try:
            identity.validate_hs256(token(claims), ISSUER, AUDIENCE, SECRET, now=now)
            check(False, label + " is rejected")
        except identity.IdentityError:
            check(True, label + " is rejected")
    parts = token(good).split(".")
    header = json.loads(base64.urlsafe_b64decode(parts[0] + "=="))
    header["alg"] = "none"
    swapped = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    try:
        identity.validate_hs256(swapped + "." + parts[1] + "." + parts[2], ISSUER, AUDIENCE, SECRET, now=now)
        check(False, "an alg change breaks the signature")
    except identity.IdentityError:
        check(True, "an alg change breaks the signature")
    httpd = server.serve(tempfile.mkdtemp(prefix="phase3-id-"), "", port=0, auth_mode="entra", with_worker=False)
    port = httpd.server_address[1]
    try:
        status, health = call(port, None, "GET", "/api/health")
        check(status == 200 and health["auth"] == "external" and health["commands_enabled"] is False,
              "external mode does not advertise a real provider")
        status, _login = call(port, None, "POST", "/api/login", {"username": "ada", "password": "admin-password-1"})
        check(status == 404, "local login is disabled in external mode")
        status, session = call(port, token(good), "GET", "/api/session")
        check(status == 200 and session["username"] == "ada" and session["csrf"] == "", "a bearer token opens a session without a cookie")
        body = b"isolated-bytes"
        status, saved_row = call(port, token(good), "POST", "/api/evidence", {
            "filename": "a.lines",
            "content_b64": base64.b64encode(body).decode("ascii"),
            "transport": "replay",
            "evidence_class": "contributor",
            "confirm": HA.CONFIRM,
        })
        check(status == 200 and saved_row.get("owner_id") == "acct-1", "submission is attributed to the token subject")
        other = token(dict(good, sub="acct-2", preferred_username="bea"))
        status, visible = call(port, other, "GET", "/api/evidence")
        check(status == 200 and visible["evidence"] == [], "another contributor cannot see that evidence")
        admin = token(dict(good, sub="acct-admin", role="admin", preferred_username="admin"))
        status, audit = call(port, admin, "GET", "/api/audit")
        check(status == 200 and any(row.get("actor") == "ada" for row in audit["audit"]),
              "the audit actor is the token username")
    finally:
        httpd.lab.close()
        httpd.shutdown()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    if fails:
        print("PHASE3 IDENTITY FAILED")
        sys.exit(1)
    print("PHASE3 IDENTITY PASSED")


if __name__ == "__main__":
    main()
