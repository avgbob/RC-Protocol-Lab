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
import sys
import tempfile
import threading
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
import jobs  # noqa: E402
from store import Store, StoreError  # noqa: E402

UI = os.path.join(APP, "ui.html")
FIXTURE = os.path.join(ROOT, "hopdiag-ng", "host", "tests", "data", "hopdiag_one_trial.lines")
VERSION = "hosted-0.1"
CLASSES = {"fixture", "replay", "contributor", "preserved-simulator", "historical-bench"}
TRANSPORTS = {"sim", "replay", "web-serial", "native-serial"}
NAME = re.compile(r"[^/\\:*?\"<>|]{1,180}")
# Host names this server answers to. The page carries the token, so a request whose Host is anything else (DNS
# rebinding: a hostile page that re-points its own name at 127.0.0.1) gets 421 and never sees the page or the API.
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
EXPORT_MAX = int(os.environ.get("HOSTED_EXPORT_MAX_BYTES", str(512 << 20)))


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Lab:
    def __init__(self, root, token, max_bytes, timeout_s, max_running, with_worker, allowed_hosts=None):
        self.root = root
        self.allowed_hosts = set(allowed_hosts or LOOPBACK_HOSTS)
        self.token = token
        self.max_bytes = max_bytes
        self.timeout_s = timeout_s
        self.store = Store(root, max_running=max_running)
        self.stop = threading.Event()
        self.worker = None
        if with_worker:
            self.worker = threading.Thread(
                target=jobs.loop, args=(self.store, timeout_s, self.stop.is_set), daemon=True,
            )
            self.worker.start()

    def close(self):
        self.stop.set()
        self.store.close()


def serve(root, token, host="127.0.0.1", port=0, max_bytes=32 << 20, timeout_s=180, max_running=2, with_worker=True,
          allowed_hosts=None):
    lab = Lab(root, token, max_bytes, timeout_s, max_running, with_worker, allowed_hosts)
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

        def _authorized(self):
            return hmac.compare_digest(self.headers.get("X-HDNG-Token") or "", lab.token)

        def _host_allowed(self):
            host = (self.headers.get("Host") or "").strip().lower()
            if host.startswith("["):
                name = host.split("]")[0] + "]"
            else:
                name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
            return name in lab.allowed_hosts

        def _read_body(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError as exc:
                raise ApiError("Content-Length is not a number") from exc
            if n < 0:
                raise ApiError("Content-Length is negative")
            if n > lab.max_bytes:
                raise ApiError("request too large", 413)
            raw = self.rfile.read(n) if n else b""
            if not raw:
                return {}
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
                raise ApiError("request is not JSON") from exc
            if not isinstance(body, dict):
                raise ApiError("request must be a JSON object")
            return body

        def _handle(self, method):
            path = urlparse(self.path).path
            if not self._host_allowed():
                return self._json(421, {"error": "this server answers only to its configured host names", "ok": False})
            try:
                if path == "/api/health" and method == "GET":
                    return self._json(200, {
                        "ok": True, "service": "hosted-protocol-lab", "read_only": True,
                        "commands_enabled": False, "hardware_validated": False,
                    })
                if path == "/" and method == "GET":
                    page = open(UI, encoding="utf-8").read()
                    page = page.replace("__TOKEN__", lab.token).replace("__VERSION__", VERSION).replace("__HOSTED__", "1")
                    return self._send(200, page, "text/html; charset=utf-8")
                if path.startswith("/ux/") and method == "GET":
                    # design-system assets the page loads (UX integration): static files from app/ux only, the same
                    # whitelist as the localhost app (hdng_app.py)
                    name = path[4:]
                    kinds = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
                    f = os.path.join(APP, "ux", name)
                    if not re.fullmatch(r"[a-z0-9_-]+\.(js|css)", name) or not os.path.isfile(f):
                        return self._send(404, "not found", "text/plain")
                    return self._send(200, open(f, "rb").read(), kinds[os.path.splitext(name)[1]])
                if path.startswith("/api/") and not self._authorized():
                    return self._json(403, {"error": "open the application page again (token)"})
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
                    return self._json(200, {"evidence": lab.store.list_evidence()})
                if path == "/api/agent/tools" and method == "GET":
                    return self._json(200, {"tools": agent.tool_list(), "commands_enabled": False})
                if path == "/api/export" and method == "GET":
                    with tempfile.TemporaryDirectory(prefix="hosted-export-") as workdir:
                        destination = os.path.join(workdir, "lab-export.zip")
                        lab.store.export_zip(destination, max_bytes=EXPORT_MAX)
                        data = open(destination, "rb").read()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Content-Disposition", 'attachment; filename="lab-export.zip"')
                    self.end_headers()
                    return self.wfile.write(data)
                parts = [part for part in path.split("/") if part]
                if method == "GET" and parts[:2] == ["api", "jobs"] and len(parts) == 3:
                    return self._json(200, lab.store.get_job(parts[2]))
                body = self._read_body() if method == "POST" else {}
                if path == "/api/hopdiag-log/analyze" and method == "POST":
                    content, filename = _content(body)
                    result = HA.analyze_capture(
                        content, body.get("confirm", ""), filename,
                        preserve_dir=os.path.join(lab.root, "hopdiag-log-originals"),
                        timeout_s=lab.timeout_s, deployment="hosted-python",
                    )
                    _remember(lab, content, filename, "replay", "replay", {}, result["capture_sha256"])
                    result["_status"] = 200 if result.get("ok") else 422
                    return self._json(result.pop("_status"), result)
                if path == "/api/evidence" and method == "POST":
                    return self._json(200, _accept_evidence(lab, body))
                if path == "/api/jobs" and method == "POST":
                    if body.get("confirm") != HA.CONFIRM:
                        raise ApiError("explicit authorization required. Type exactly: %s" % HA.CONFIRM)
                    return self._json(202, lab.store.enqueue(str(body.get("evidence_id") or "")))
                if method == "POST" and parts[:2] == ["api", "jobs"] and len(parts) == 4 and parts[3] == "cancel":
                    return self._json(200, lab.store.request_cancel(parts[2]))
                if path == "/api/agent/invoke" and method == "POST":
                    result = agent.invoke(lab.store, str(body.get("tool") or ""), body.get("arguments") or {}, body.get("confirm"))
                    return self._json(200, {"ok": True, "tool": body.get("tool"), "result": result, "commands_enabled": False})
                raise ApiError("not found", 404)
            except (BrokenPipeError, ConnectionResetError):
                return
            except (ApiError, StoreError, HA.AnalyzeError) as exc:
                status = getattr(exc, "status", 400)
                return self._json(status, {"error": str(exc), "ok": False})
            except Exception as exc:  # noqa: BLE001
                return self._json(500, {"error": "%s: %s" % (type(exc).__name__, exc), "ok": False})

    return Handler


def _content(body):
    encoded = body.get("content_b64")
    if not isinstance(encoded, str) or not encoded:
        raise ApiError("submit content_b64 of the original file bytes and a filename")
    try:
        content = base64.b64decode(encoded, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise ApiError("content_b64 is not valid base64") from exc
    filename = str(body.get("filename") or "")
    if not NAME.fullmatch(filename):
        raise ApiError("filename must be a single file name, not a path")
    declared = body.get("declared_sha256")
    digest = hashlib.sha256(content).hexdigest()
    if declared is not None and declared != digest:
        raise ApiError("declared SHA-256 does not match the original bytes (%s). Nothing was stored." % digest)
    return content, filename


def _accept_evidence(lab, body):
    if body.get("confirm") != HA.CONFIRM:
        raise ApiError("explicit authorization required. Type exactly: %s" % HA.CONFIRM)
    content, filename = _content(body)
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
    }
    item = lab.store.add_evidence(digest, filename, content, transport, evidence_class, clocks, manifest, body.get("contributor"))
    item["commands_enabled"] = False
    return item


def _remember(lab, content, filename, transport, evidence_class, clocks, digest):
    try:
        lab.store.add_evidence(digest, filename, content, transport, evidence_class, clocks or {
            "firmware_timestamps_are_not_rf_timestamps": True,
            "browser_timestamps_are_not_rf_timestamps": True,
        }, {"capture_sha256": digest, "transport": transport, "commands_enabled": False})
    except StoreError:
        return


def main():
    parser = argparse.ArgumentParser(description="Hosted read-only protocol lab")
    parser.add_argument("--root", default=os.environ.get("HOSTED_ROOT", os.path.join(os.getcwd(), "hosted-data")))
    parser.add_argument("--host", default=os.environ.get("HOSTED_BIND", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("HOSTED_PORT", "8080")))
    parser.add_argument("--token", default=os.environ.get("HOSTED_TOKEN", ""))
    parser.add_argument("--max-bytes", type=int, default=int(os.environ.get("HOSTED_MAX_BYTES", str(32 << 20))))
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("HOSTED_TIMEOUT", "180")))
    parser.add_argument("--no-worker", action="store_true")
    parser.add_argument("--allowed-hosts", default=os.environ.get("HOSTED_ALLOWED_HOSTS", ""),
                        help="comma-separated Host names to answer (default: loopback names only)")
    args = parser.parse_args()
    token = args.token or os.urandom(16).hex()
    os.makedirs(args.root, exist_ok=True)
    httpd = serve(
        args.root, token, host=args.host, port=args.port, max_bytes=args.max_bytes,
        timeout_s=args.timeout, with_worker=not args.no_worker,
        allowed_hosts=[h.strip().lower() for h in args.allowed_hosts.split(",") if h.strip()] or None,
    )
    print("hosted protocol lab http://%s:%d/ token %s" % (args.host, httpd.server_address[1], token), flush=True)
    try:
        httpd.thread.join()
    except KeyboardInterrupt:
        httpd.lab.close()
        httpd.shutdown()


if __name__ == "__main__":
    main()
