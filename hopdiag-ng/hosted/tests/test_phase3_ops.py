#!/usr/bin/env python3
"""Logs, diagnostics, heartbeat, and backup status. No Docker and no hardware."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HOSTED)

import ops  # noqa: E402
import server  # noqa: E402
from store import Store  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def call(port, method, path, token=None, payload=None, extra=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if data is not None:
        headers["Content-Type"] = "application/json"
    if extra:
        headers.update(extra)
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def main():
    err = io.StringIO()
    old = sys.stderr
    sys.stderr = err
    try:
        ops.log_event("unit", username="ada", password="secret-value", token="nope")
    finally:
        sys.stderr = old
    line = json.loads(err.getvalue().strip())
    check(line["event"] == "unit" and line["username"] == "ada" and "password" not in line and "token" not in line,
          "a log line is JSON and drops secrets")
    root = tempfile.mkdtemp(prefix="phase3-ops-")
    store = Store(root, max_store_bytes=10)
    body = b"123456789"
    digest = hashlib.sha256(body).hexdigest()
    store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "owner")
    report = ops.diagnostics(store)
    check(report["used_bytes"] == 9 and report["capacity_warning"] and report["store"] == "sqlite",
          "diagnostics warns above 80 percent of the cap")
    check(ops.write_heartbeat(root, min_interval=0) is True, "a worker heartbeat file is written")
    check(ops.write_heartbeat(root, min_interval=30) is False, "heartbeat writes are throttled")
    check(json.loads(open(os.path.join(root, "worker-heartbeat.json"), encoding="utf-8").read())["commands_enabled"] is False,
          "the heartbeat does not enable commands")
    archive = os.path.join(root, "lab.tar")
    backed = subprocess.run(["sh", os.path.join(HOSTED, "backup.sh"), root, archive], capture_output=True, text=True)
    status = json.loads(open(os.path.join(root, "backup-status.json"), encoding="utf-8").read())
    check(backed.returncode == 0 and status["ok"] is True and "power-loss" in status["note"],
          "backup.sh records a verified archive without calling it power-loss safe")
    httpd = server.serve(tempfile.mkdtemp(prefix="phase3-ops-http-"), "", port=0, auth_mode="local", with_worker=False,
                         bootstrap=("admin", "admin-password-1"))
    port = httpd.server_address[1]
    try:
        status_code, admin = call(port, "POST", "/api/login", payload={"username": "admin", "password": "admin-password-1"},
                                  extra={"X-Return-Token": "1"})
        check(status_code == 200 and admin.get("token"), "admin login returns a bearer token")
        status_code, diag = call(port, "GET", "/api/admin/diagnostics", token=admin["token"])
        check(status_code == 200 and diag["commands_enabled"] is False and "jobs" in diag, "an admin can read diagnostics")
        status_code, _created = call(port, "POST", "/api/accounts", token=admin["token"], payload={
            "username": "contrib", "password": "contrib-password-1", "role": "contributor",
        })
        check(status_code == 201, "an admin can create a contributor")
        status_code, contrib = call(port, "POST", "/api/login", payload={"username": "contrib", "password": "contrib-password-1"},
                                    extra={"X-Return-Token": "1"})
        status_code, denied = call(port, "GET", "/api/admin/diagnostics", token=contrib.get("token"))
        check(status_code == 403, "a contributor cannot read diagnostics")
    finally:
        httpd.lab.close()
        httpd.shutdown()
    if fails:
        print("PHASE3 OPS FAILED")
        sys.exit(1)
    print("PHASE3 OPS PASSED")


if __name__ == "__main__":
    main()
