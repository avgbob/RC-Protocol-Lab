#!/usr/bin/env python3
"""Hosted read-only protocol lab.

Serves the same ui.html as the localhost application, stores original capture
bytes, and runs the existing Python analyzers on authorized evidence.
It does not open a serial port and it does not send a firmware or RF command.

Bind address defaults to 127.0.0.1. This is not a public deployment.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.path.join(HERE, "..", "app"))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
if APP not in sys.path:
    sys.path.insert(0, APP)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hopdiag_log_analyze as HA  # noqa: E402
import agent  # noqa: E402
import auth  # noqa: E402
import identity  # noqa: E402
import jobs  # noqa: E402
import ops  # noqa: E402
from store import Store, StoreError  # noqa: E402

UI = os.path.join(APP, "ui.html")
FIXTURE = os.path.join(ROOT, "hopdiag-ng", "host", "tests", "data", "hopdiag_one_trial.lines")
VERSION = "hosted-0.2"
CLASSES = {"fixture", "replay", "contributor", "preserved-simulator", "historical-bench"}
TRANSPORTS = {"sim", "replay", "web-serial", "native-serial"}
NAME = re.compile(r"[^/\\:*?\"<>|]{1,180}")
# Request-time export ceiling. A test can lower this without rebuilding the process.
# The handler uses the smaller of this value and the server's own max_export_bytes.
EXPORT_MAX = int(os.environ.get("HOSTED_EXPORT_MAX_BYTES", str(512 << 20)))


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _json_depth(value, depth, limit=32):
    if depth > limit:
        raise ApiError("JSON is nested too deeply", 400)
    if isinstance(value, dict):
        for item in value.values():
            _json_depth(item, depth + 1, limit)
    elif isinstance(value, list):
        for item in value:
            _json_depth(item, depth + 1, limit)


class Lab:
    def __init__(self, root, token, max_bytes, timeout_s, max_running, with_worker, auth_mode="token",
                 max_capture=None, max_store_bytes=512 << 20, bootstrap=None, allowed_hosts=None,
                 max_export_bytes=512 << 20, queue_limit=8, identity_provider=None):
        self.root = root
        self.auth_mode = auth_mode
        self.identity = identity_provider
        self.token = token if auth_mode == "token" else ""
        self.max_bytes = max_bytes
        self.max_capture = max_bytes if max_capture is None else max_capture
        self.max_export_bytes = max_export_bytes
        self.allowed_hosts = {item.lower() for item in (allowed_hosts or ("localhost", "127.0.0.1", "::1"))}
        self.timeout_s = timeout_s
        self.store = Store(root, max_running=max_running, queue_limit=queue_limit, max_store_bytes=max_store_bytes)
        self.limiter = auth.RateLimiter()
        self.created_bootstrap = False
        self.stop = threading.Event()
        self.worker = None
        if auth_mode == "local" and bootstrap and self.store.count_accounts() == 0:
            username, password = bootstrap
            self.store.create_account(username, auth.hash_password(password), "admin")
            self.store.audit(username, "bootstrap-admin", username, "first local administrator")
            self.created_bootstrap = True
        if with_worker:
            self.store.recover_abandoned()
            self.worker = threading.Thread(
                target=jobs.loop, args=(self.store, timeout_s, self.stop.is_set),
                kwargs={"on_idle": lambda: ops.write_heartbeat(root)},
                daemon=True,
                name="hosted-worker",
            )
            self.worker.start()

    def close(self):
        self.stop.set()
        self.store.close()


def serve(root, token, host="127.0.0.1", port=0, max_bytes=32 << 20, timeout_s=180, max_running=2,
          with_worker=True, auth_mode="token", max_capture=None, max_store_bytes=512 << 20, bootstrap=None,
          allowed_hosts=None, max_export_bytes=512 << 20, queue_limit=8):
    if auth_mode == "token" and not auth.loopback(host):
        raise RuntimeError("shared-token authentication is loopback-only. Refusing to bind %s. Nothing was started." % host)
    provider = None
    if auth_mode in ("entra", "supabase"):
        if auth.external_provider(auth_mode) != "simulated":
            raise RuntimeError("external authentication did not start. Nothing was started.")
        provider = identity.load_simulation(auth_mode)
        auth_mode = "external"
    elif auth_mode not in ("token", "local"):
        raise RuntimeError(str(auth.external_provider(auth_mode)))
    lab = Lab(
        root, token, max_bytes, timeout_s, max_running, with_worker,
        auth_mode=auth_mode, max_capture=max_capture, max_store_bytes=max_store_bytes, bootstrap=bootstrap,
        allowed_hosts=allowed_hosts, max_export_bytes=max_export_bytes, queue_limit=queue_limit,
        identity_provider=provider,
    )
    httpd = ThreadingHTTPServer((host, port), handler_for(lab))
    httpd.lab = lab
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    httpd.thread = thread
    return httpd


def handler_for(lab):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            return

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                return

        def _json(self, code, payload):
            self._send(code, json.dumps(payload, default=str))

        def _cookies(self):
            found = {}
            for part in (self.headers.get("Cookie") or "").split(";"):
                if "=" in part:
                    key, value = part.strip().split("=", 1)
                    found[key] = value
            return found

        def _actor(self):
            if lab.auth_mode == "token":
                presented = self.headers.get("X-HDNG-Token") or ""
                if lab.token and hmac.compare_digest(presented, lab.token):
                    return {"id": "dev-token", "username": "dev-token", "role": "admin", "via": "token", "csrf": ""}
                return None
            if lab.auth_mode == "external":
                header = self.headers.get("Authorization") or ""
                if not header.startswith("Bearer "):
                    return None
                try:
                    return lab.identity.validate(header[7:].strip())
                except identity.IdentityError as exc:
                    ops.log_event("identity-rejected", reason=str(exc))
                    return None
            header = self.headers.get("Authorization") or ""
            if header.startswith("Bearer "):
                token, via = header[7:].strip(), "bearer"
            else:
                token, via = self._cookies().get("lab_session", ""), "cookie"
            if not token:
                return None
            session = lab.store.auth_session(auth.token_hash(token))
            if not session:
                return None
            return {
                "id": session["account_id"], "username": session["username"], "role": session["role"],
                "via": via, "csrf": session["csrf"],
            }

        def _require(self, roles=None):
            actor = self._actor()
            if actor is None:
                if lab.auth_mode == "token":
                    raise ApiError("open the application page again (token)", 403)
                raise ApiError("sign in required", 401)
            if actor["via"] == "cookie" and self.command not in ("GET", "HEAD"):
                if not actor["csrf"] or self.headers.get("X-CSRF-Token") != actor["csrf"]:
                    raise ApiError("cross-site request blocked", 403)
            if roles and actor["role"] not in roles:
                raise ApiError("this account cannot do that", 403)
            return actor

        def _client_ip(self):
            return self.client_address[0] if self.client_address else ""

        def _login(self):
            if lab.auth_mode != "local":
                raise ApiError("local accounts are not enabled on this server", 404)
            body = self._read_body()
            username = str(body.get("username") or "")
            password = str(body.get("password") or "")
            ip = self._client_ip()
            key = "%s|%s" % (ip, username)
            if not lab.limiter.allow(key):
                lab.store.audit(username or "unknown", "login-rate-limited", username, "too many attempts", ip)
                raise ApiError("too many sign-in attempts. Wait and try again.", 429)
            account = lab.store.account_by_username(username)
            if not account or account["disabled"] or not auth.verify_password(password, account["password_hash"]):
                lab.store.audit(username or "unknown", "login-failed", username, "rejected", ip)
                ops.log_event("login-failed", username=username or "unknown", ip=ip)
                raise ApiError("unknown account or password", 401)
            lab.limiter.clear(key)
            secret = auth.new_secret()
            csrf = auth.new_secret()
            lab.store.create_auth_session(account["id"], auth.token_hash(secret), csrf)
            lab.store.audit(username, "login", account["id"], account["role"], ip)
            payload = {"ok": True, "username": username, "role": account["role"], "csrf": csrf}
            if self.headers.get("X-Return-Token") == "1":
                payload["token"] = secret
            data = json.dumps(payload).encode("utf-8")
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Set-Cookie", "lab_session=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200" % secret)
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                return

        def _visible(self, actor, evidence_id):
            item = lab.store.get_evidence(evidence_id)
            if actor["role"] == "contributor" and item.get("owner_id") != actor["id"]:
                raise StoreError("unknown evidence", 404)
            return item

        def _content_length(self):
            raw_n = self.headers.get("Content-Length")
            if raw_n is None or raw_n == "":
                return 0
            try:
                n = int(raw_n)
            except ValueError as exc:
                raise ApiError("Content-Length is not an integer", 400) from exc
            if n < 0:
                raise ApiError("Content-Length must not be negative", 400)
            return n

        def _read_body(self):
            n = self._content_length()
            if n > lab.max_bytes:
                raise ApiError("request too large", 413)
            raw = self.rfile.read(n) if n else b""
            if not raw:
                return {}
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
                raise ApiError("request is not JSON", 400) from exc
            if not isinstance(body, dict):
                raise ApiError("request must be a JSON object", 400)
            _json_depth(body, 0)
            return body

        def _host_allowed(self):
            host = (self.headers.get("Host") or "").strip().lower()
            if host.startswith("["):
                name = host[1:].split("]", 1)[0]
            elif host.count(":") == 1:
                name = host.split(":", 1)[0]
            else:
                name = host
            return name in lab.allowed_hosts

        def _handle(self, method):
            path = urlparse(self.path).path
            try:
                if not self._host_allowed():
                    return self._json(421, {"error": "this host is not allowed to use the lab", "ok": False})
                if self.headers.get("Content-Length") not in (None, ""):
                    self._content_length()
                if path == "/api/health" and method == "GET":
                    return self._json(200, {
                        "ok": True, "service": "hosted-protocol-lab", "read_only": True,
                        "commands_enabled": False, "hardware_validated": False, "auth": lab.auth_mode,
                    })
                if path == "/api/ready" and method == "GET":
                    try:
                        lab.store.ping()
                        if not os.access(lab.store.blob_dir, os.W_OK):
                            raise OSError("blob directory is not writable")
                    except Exception as exc:  # noqa: BLE001
                        return self._json(503, {"ok": False, "ready": False, "error": str(exc)})
                    return self._json(200, {
                        "ok": True, "ready": True, "store": "sqlite", "auth": lab.auth_mode,
                        "commands_enabled": False, "hardware_validated": False,
                    })
                if path == "/" and method == "GET":
                    page = open(UI, encoding="utf-8").read()
                    embedded = lab.token if lab.auth_mode == "token" else ""
                    page = (page.replace("__TOKEN__", embedded)
                            .replace("__AUTH__", "local" if lab.auth_mode == "local" else "token")
                            .replace("__VERSION__", VERSION).replace("__HOSTED__", "1"))
                    return self._send(200, page, "text/html; charset=utf-8")
                if path.startswith("/ux/") and method == "GET":
                    # Design-system assets. Same whitelist as the localhost app. Host allowlist already applied.
                    name = path[4:]
                    kinds = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
                    asset = os.path.join(APP, "ux", name)
                    if (not re.fullmatch(r"[a-z0-9_-]+\.(js|css)", name) or os.path.islink(asset)
                            or not os.path.isfile(asset)):
                        return self._send(404, "not found", "text/plain")
                    return self._send(200, open(asset, "rb").read(), kinds[os.path.splitext(name)[1]])
                if path == "/api/login" and method == "POST":
                    return self._login()
                if path == "/api/session" and method == "GET":
                    actor = self._actor()
                    if actor is None:
                        return self._json(401, {"error": "sign in required", "ok": False})
                    return self._json(200, {"ok": True, "username": actor["username"], "role": actor["role"], "csrf": actor["csrf"]})
                if path.startswith("/api/"):
                    actor = self._require()
                else:
                    actor = None
                    raise ApiError("not found", 404)
                if path == "/api/state" and method == "GET":
                    return self._json(200, {
                        "version": VERSION, "receive_only": True, "hardware_validated": False,
                        "hosted": True, "commands_enabled": False,
                        "running": None, "sim_worlds": [], "corpora": [], "checks": [],
                        "instruments": [], "allowlist": [],
                        "capabilities": {"hardware_validated": False, "commands_enabled": False},
                    })
                if path == "/api/hopdiag-log/compatibility" and method == "GET":
                    info = HA.compatibility()
                    info["deployment"] = "hosted-python"
                    info["hosted"] = True
                    info["commands_enabled"] = False
                    return self._json(200, info)
                if path == "/api/sim-fixture" and method == "GET":
                    if not os.path.isfile(FIXTURE):
                        raise ApiError("the simulated instrument fixture is not in this installation", 404)
                    content = open(FIXTURE, "rb").read()
                    return self._json(200, {
                        "evidence_class": "fixture",
                        "filename": "sim-instrument.lines",
                        "note": "Constructed one-trial mode A log. Not a bench capture and not hardware.",
                        "content_b64": base64.b64encode(content).decode("ascii"),
                        "sha256": hashlib.sha256(content).hexdigest(),
                        "commands_enabled": False,
                    })
                if path == "/api/evidence" and method == "GET":
                    owner = actor["id"] if actor["role"] == "contributor" else None
                    return self._json(200, {"evidence": lab.store.list_evidence(owner)})
                if path == "/api/agent/tools" and method == "GET":
                    return self._json(200, {"tools": agent.tool_list(), "commands_enabled": False, "provider": "deterministic-local"})
                if path == "/api/audit" and method == "GET":
                    self._require(("admin",))
                    return self._json(200, {"audit": lab.store.list_audit()})
                if path == "/api/export" and method == "GET":
                    self._require(("admin",))
                    folder = tempfile.mkdtemp(prefix="hosted-export-")
                    try:
                        destination = os.path.join(folder, "lab-export.zip")
                        cap = min(int(lab.max_export_bytes), int(EXPORT_MAX))
                        lab.store.export_zip(destination, cap)
                        data = open(destination, "rb").read()
                    finally:
                        shutil.rmtree(folder, ignore_errors=True)
                    try:
                        self.send_response(200)
                        self.send_header("Content-Type", "application/zip")
                        self.send_header("Content-Length", str(len(data)))
                        self.send_header("Content-Disposition", 'attachment; filename="lab-export.zip"')
                        self.end_headers()
                        return self.wfile.write(data)
                    except (BrokenPipeError, ConnectionResetError):
                        return
                parts = [part for part in path.split("/") if part]
                if method == "GET" and parts[:2] == ["api", "jobs"] and len(parts) == 3:
                    job = lab.store.get_job(parts[2])
                    self._visible(actor, job["evidence_id"])
                    return self._json(200, job)
                body = self._read_body() if method == "POST" else {}
                if path == "/api/hopdiag-log/analyze" and method == "POST":
                    self._require(("admin", "researcher"))
                    admitted = dict(body)
                    admitted.setdefault("transport", "replay")
                    admitted.setdefault("evidence_class", "replay")
                    item = _accept_evidence(lab, admitted, actor)
                    job = lab.store.enqueue(item["id"])
                    lab.store.audit(actor["username"], "enqueue", job["id"], item["id"], self._client_ip())
                    current = _wait_for_job(lab, job["id"])
                    result = dict(current.get("result") or {})
                    if current["status"] == "succeeded" and result.get("ok") is True:
                        return self._json(200, result)
                    if result:
                        result["ok"] = False
                        result.setdefault("error", current.get("error") or "analyzer did not succeed")
                        return self._json(422, result)
                    return self._json(422, {
                        "ok": False,
                        "error": current.get("error") or "analyzer did not succeed",
                        "capture_sha256": item["sha256"],
                    })
                if path == "/api/evidence" and method == "POST":
                    return self._json(200, _accept_evidence(lab, body, actor))
                if path == "/api/jobs" and method == "POST":
                    if body.get("confirm") != HA.CONFIRM:
                        raise ApiError("explicit authorization required. Type exactly: %s" % HA.CONFIRM)
                    evidence_id = str(body.get("evidence_id") or "")
                    self._visible(actor, evidence_id)
                    job = lab.store.enqueue(evidence_id)
                    lab.store.audit(actor["username"], "enqueue", job["id"], evidence_id, self._client_ip())
                    return self._json(202, job)
                if method == "POST" and parts[:2] == ["api", "jobs"] and len(parts) == 4 and parts[3] == "cancel":
                    job = lab.store.get_job(parts[2])
                    self._visible(actor, job["evidence_id"])
                    return self._json(200, lab.store.request_cancel(parts[2]))
                if path == "/api/accounts" and method == "POST":
                    self._require(("admin",))
                    username = str(body.get("username") or "").strip()
                    role = str(body.get("role") or "")
                    if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", username):
                        raise ApiError("username must be 2 to 64 letters, digits, dot, underscore or hyphen")
                    created = lab.store.create_account(username, auth.hash_password(str(body.get("password") or "")), role)
                    lab.store.audit(actor["username"], "create-account", created["id"], role, self._client_ip())
                    return self._json(201, created)
                if path == "/api/logout" and method == "POST":
                    header = self.headers.get("Authorization") or ""
                    secret = header[7:].strip() if header.startswith("Bearer ") else self._cookies().get("lab_session", "")
                    if secret:
                        lab.store.delete_auth_session(auth.token_hash(secret))
                    lab.store.audit(actor["username"], "logout", actor["id"], None, self._client_ip())
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Set-Cookie", "lab_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
                    data = b'{"ok": true}'
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    return self.wfile.write(data)
                if path == "/api/admin/diagnostics" and method == "GET":
                    if actor["role"] != "admin":
                        raise ApiError("this account cannot do that", 403)
                    return self._json(200, ops.diagnostics(lab.store))
                if path == "/api/agent/invoke" and method == "POST":
                    result = agent.invoke(lab.store, str(body.get("tool") or ""), body.get("arguments") or {}, body.get("confirm"), actor)
                    return self._json(200, {"ok": True, "tool": body.get("tool"), "result": result, "commands_enabled": False})
                if path == "/api/mcp" and method == "POST":
                    return self._json(200, agent.mcp(lab.store, body, actor))
                raise ApiError("not found", 404)
            except (BrokenPipeError, ConnectionResetError):
                return
            except (ApiError, StoreError, HA.AnalyzeError) as exc:
                status = getattr(exc, "status", 400)
                return self._json(status, {"error": str(exc), "ok": False})
            except Exception as exc:  # noqa: BLE001
                ops.log_event("request-error", path=path, error=type(exc).__name__)
                return self._json(500, {"error": "%s: %s" % (type(exc).__name__, exc), "ok": False})

    return Handler


def _content(body, max_capture):
    encoded = body.get("content_b64")
    if not isinstance(encoded, str) or not encoded:
        raise ApiError("submit content_b64 of the original file bytes and a filename")
    try:
        content = base64.b64decode(encoded, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise ApiError("content_b64 is not valid base64") from exc
    if len(content) > max_capture:
        raise ApiError("capture is larger than the configured limit. Nothing was stored.", 413)
    filename = str(body.get("filename") or "")
    if not NAME.fullmatch(filename):
        raise ApiError("filename must be a single file name, not a path")
    declared = body.get("declared_sha256")
    digest = hashlib.sha256(content).hexdigest()
    if declared is not None and declared != digest:
        raise ApiError("declared SHA-256 does not match the original bytes (%s). Nothing was stored." % digest)
    return content, filename


def _accept_evidence(lab, body, actor):
    if body.get("confirm") != HA.CONFIRM:
        raise ApiError("explicit authorization required. Type exactly: %s" % HA.CONFIRM)
    content, filename = _content(body, lab.max_capture)
    if not content:
        raise ApiError("the file is empty")
    transport = str(body.get("transport") or "")
    if transport not in TRANSPORTS:
        raise ApiError("transport must be one of %s" % ", ".join(sorted(TRANSPORTS)))
    evidence_class = str(body.get("evidence_class") or "contributor")
    if evidence_class not in CLASSES:
        raise ApiError("unknown evidence class")
    clocks = body.get("clocks") or {}
    if not isinstance(clocks, dict):
        raise ApiError("clocks must be an object")
    clocks = dict(clocks)
    clocks["firmware_timestamps_are_not_rf_timestamps"] = True
    clocks["browser_timestamps_are_not_rf_timestamps"] = True
    digest = hashlib.sha256(content).hexdigest()
    owner = None if actor["id"] == "dev-token" else actor["id"]
    described = body.get("contributor")
    manifest = {
        "capture_sha256": digest,
        "size": len(content),
        "filename": filename,
        "transport": transport,
        "evidence_class": evidence_class,
        "class_is_operator_label": True,
        "clocks": clocks,
        "chunks": body.get("chunks") if isinstance(body.get("chunks"), list) else [],
        "commands_enabled": False,
        "owner": actor["username"],
    }
    if described is not None and str(described) != actor["username"]:
        manifest["described_contributor"] = str(described)
    item = lab.store.add_evidence(
        digest, filename, content, transport, evidence_class, clocks, manifest,
        actor["username"], owner,
    )
    lab.store.audit(actor["username"], "submit-evidence", item["id"], digest, None)
    item["commands_enabled"] = False
    return item


def _wait_for_job(lab, job_id):
    """Wait until a worker finishes this job. Do not claim it and do not analyze it.

    The API process stays free of analyzer work, including when it was started
    with --no-worker. A missing or stopped worker leaves the job queued and
    this raises 504 once the deadline passes. The original bytes stay stored.
    """
    deadline = time.monotonic() + max(1, lab.timeout_s)
    while True:
        current = lab.store.get_job(job_id)
        if current["status"] in ("succeeded", "failed", "cancelled"):
            return current
        if time.monotonic() >= deadline:
            raise ApiError(
                "analysis did not finish within the timeout. The original bytes remain in the evidence store.",
                504,
            )
        time.sleep(0.05)


def main():
    parser = argparse.ArgumentParser(description="Hosted read-only protocol lab")
    parser.add_argument("--root", default=os.environ.get("HOSTED_ROOT", os.path.join(os.getcwd(), "hosted-data")))
    parser.add_argument("--host", default=os.environ.get("HOSTED_BIND", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("HOSTED_PORT", "8080")))
    parser.add_argument("--token", default=os.environ.get("HOSTED_TOKEN", ""))
    parser.add_argument("--auth", default=os.environ.get("HOSTED_AUTH", "local"))
    parser.add_argument("--max-bytes", type=int, default=int(os.environ.get("HOSTED_MAX_BYTES", str(32 << 20))))
    parser.add_argument("--max-store-bytes", type=int, default=int(os.environ.get("HOSTED_MAX_STORE_BYTES", str(512 << 20))))
    parser.add_argument("--queue-limit", type=int, default=int(os.environ.get("HOSTED_QUEUE_LIMIT", "8")))
    parser.add_argument("--max-running", type=int, default=int(os.environ.get("HOSTED_MAX_RUNNING", "2")))
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("HOSTED_TIMEOUT", "180")))
    parser.add_argument("--no-worker", action="store_true")
    parser.add_argument("--allowed-hosts", default=os.environ.get("HOSTED_ALLOWED_HOSTS", "localhost,127.0.0.1,::1"))
    parser.add_argument("--max-export-bytes", type=int, default=int(os.environ.get("HOSTED_EXPORT_MAX_BYTES", str(512 << 20))))
    args = parser.parse_args()
    requested = args.auth
    if os.environ.get("HOSTED_DATABASE_URL", "").strip():
        sys.stderr.write(
            "HOSTED_DATABASE_URL is set. The HTTP API still uses SQLite and will not start it as a substitute. Nothing was started.\n"
        )
        sys.exit(2)
    try:
        if requested in ("entra", "supabase"):
            if auth.external_provider(requested) != "simulated":
                raise RuntimeError("external authentication did not start")
            mode = requested
        elif requested == "dev-token":
            mode = "token"
        elif requested == "local":
            mode = "local"
        else:
            raise RuntimeError("HOSTED_AUTH must be local or dev-token. %s is not a public configuration." % requested)
    except auth.AuthError as exc:
        sys.stderr.write(str(exc) + "\n")
        sys.exit(2)
    if mode == "token" and not auth.loopback(args.host):
        sys.stderr.write("refusing to start: the shared development token is loopback-only and is not a public deployment. Nothing was started.\n")
        sys.exit(2)
    token = args.token or (os.urandom(16).hex() if mode == "token" else "")
    os.makedirs(args.root, exist_ok=True)
    bootstrap = None
    generated = False
    username = os.environ.get("HOSTED_BOOTSTRAP_USER", "admin")
    if mode == "local":
        password = os.environ.get("HOSTED_BOOTSTRAP_PASSWORD", "")
        if not password:
            password = auth.new_secret()
            generated = True
        bootstrap = (username, password)
    hosts = tuple(part.strip() for part in args.allowed_hosts.split(",") if part.strip())
    try:
        httpd = serve(
            args.root, token, host=args.host, port=args.port, max_bytes=args.max_bytes,
            timeout_s=args.timeout, max_running=args.max_running, with_worker=not args.no_worker,
            auth_mode=mode, bootstrap=bootstrap, allowed_hosts=hosts,
            max_export_bytes=args.max_export_bytes, max_store_bytes=args.max_store_bytes,
            queue_limit=args.queue_limit,
        )
    except RuntimeError as exc:
        sys.stderr.write(str(exc) + "\n")
        sys.exit(2)
    if mode == "local":
        if generated and httpd.lab.created_bootstrap:
            print("hosted protocol lab http://%s:%d/ local admin %s one-time password %s" % (
                args.host, httpd.server_address[1], username, password), flush=True)
        else:
            print("hosted protocol lab http://%s:%d/ local accounts (password was not printed)" % (
                args.host, httpd.server_address[1]), flush=True)
    elif mode in ("entra", "supabase"):
        print("hosted protocol lab http://%s:%d/ simulated %s HS256 checks. This is not the provider." % (
            args.host, httpd.server_address[1], mode), flush=True)
    else:
        print("hosted protocol lab http://%s:%d/ dev-token mode is loopback-only" % (
            args.host, httpd.server_address[1]), flush=True)
    try:
        httpd.thread.join()
    except KeyboardInterrupt:
        httpd.lab.close()
        httpd.shutdown()


if __name__ == "__main__":
    main()
