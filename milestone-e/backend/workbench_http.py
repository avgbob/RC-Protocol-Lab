#!/usr/bin/env python3
"""HTTP adapter of the Experiment Workbench backend (GUI_BACKEND_INTERFACE.md; Concept D C-1).

Entry point for an embedding server (hopdiag-ng/app/workbench_gui.py delegates to it):

    handle(method, "/api/workbench/<path>", body) -> dict

The dict is the documented JSON plus `ok`, `mode`, `hardware` (always false) and, on failure, `error {code, message,
recoverable, field?}` and `_status` (the HTTP status to send). One process-wide Workbench; its storage directory is
WORKBENCH_DIR (default ~/.rc-protocol-lab/workbench).

Standalone, loopback only:  python3 workbench_http.py [--port 8765]
"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workbench as W  # noqa: E402

PREFIX = "/api/workbench/"
_WB = {"impl": None}
_LOCK = threading.Lock()


def backend():
    with _LOCK:
        if _WB["impl"] is None:
            _WB["impl"] = W.Workbench()
        return _WB["impl"]


def handle(method, path, body=None):
    if not path.startswith(PREFIX):
        return {"ok": False, "mode": W.MODE, "hardware": False, "_status": 404,
                "error": {"code": "UNKNOWN_ROUTE", "message": f"not a workbench path: {path}", "recoverable": False}}
    try:
        b = backend()
        out = dict(b.handle(method, path[len(PREFIX):].strip("/"), body or {}))
        out.update(ok=True, mode=b.mode_now(), hardware=b.hardware_now(), api=W.API)   # labels from the session itself
        return out
    except W.Err as e:
        err = {"code": e.code, "message": e.message, "recoverable": e.recoverable}
        if e.field:
            err["field"] = e.field
        if e.kind:
            err["kind"], err["rule"] = e.kind, e.rule
        b = backend()
        return {"ok": False, "mode": b.mode_now(), "hardware": b.hardware_now(), "api": W.API, "error": err, "_status": e.status}


class _H(BaseHTTPRequestHandler):
    def _go(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            body = None
        out = handle(method, self.path.split("?")[0], body) if body is not None else \
            {"ok": False, "mode": W.MODE, "hardware": False, "_status": 400, "error": {"code": "SYNTAX", "message": "body is not JSON", "recoverable": True}}
        status = out.pop("_status", 200)
        data = json.dumps(out).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)

    def do_GET(self): self._go("GET")
    def do_POST(self): self._go("POST")
    def log_message(self, *a): pass


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
    srv = ThreadingHTTPServer(("127.0.0.1", port), _H)
    print(f"workbench (emulated, no hardware) on http://127.0.0.1:{port}{PREFIX}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
