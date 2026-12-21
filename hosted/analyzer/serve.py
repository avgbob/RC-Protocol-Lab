#!/usr/bin/env python3
"""HTTP front for the unmodified hopdiag analyzer.

The script beside this file is a byte copy of
hopdiag/3.1/tools/hopdiag_host/f35hd_analyze.py. This process does not
interpret trials. It writes the posted .lines text to a temp file and runs
that script.
"""

import hashlib
import json
import os
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
ANALYZER = os.path.join(ROOT, "f35hd_analyze.py")
ANALYZER_SHA = hashlib.sha256(open(ANALYZER, "rb").read()).hexdigest()
MAX_BYTES = 2_000_000
HOST = os.environ.get("ANALYZER_HOST", "127.0.0.1")
PORT = int(os.environ.get("ANALYZER_PORT", "8090"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?", 1)[0] != "/health":
            self._send(404, {"error": "not found"})
            return
        self._send(200, {"ok": True, "tool": "f35hd_analyze.py", "sha256": ANALYZER_SHA})

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/analyze":
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > MAX_BYTES:
            self._send(413, {"error": "capture must be between 1 byte and 2 MB"})
            return
        body = self.rfile.read(length)
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            self._send(400, {"error": "capture must be UTF-8 text"})
            return
        if not text.endswith("\n"):
            text += "\n"
        with tempfile.TemporaryDirectory(prefix="hopdiag-") as folder:
            path = os.path.join(folder, "capture.lines")
            out = os.path.join(folder, "out")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            try:
                result = subprocess.run(
                    ["python3", ANALYZER, path, "--out", out, "--no-windows"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                self._send(504, {"error": "analyzer exceeded 60 seconds", "sha256": ANALYZER_SHA})
                return
            report_path = os.path.join(out, "report.txt")
            report = ""
            if os.path.exists(report_path):
                with open(report_path, encoding="utf-8", errors="replace") as handle:
                    report = handle.read()
            if not report:
                report = result.stdout
            cross = next((line for line in report.splitlines() if line.startswith("ANALYZER CROSS-CHECK:")), None)
            self._send(
                200,
                {
                    "tool": "f35hd_analyze.py",
                    "sha256": ANALYZER_SHA,
                    "exitCode": result.returncode,
                    "crossCheck": cross,
                    "report": report,
                    "stderr": result.stderr[-2000:],
                },
            )

    def log_message(self, fmt, *args):
        return

    def _send(self, status, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
