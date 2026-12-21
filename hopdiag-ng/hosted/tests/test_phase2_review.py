#!/usr/bin/env python3
"""Regression tests for the independent review of phase 2 at 6cbc70e.

These checks failed on that commit (cancelled jobs stuck queued, a stale
worker could overwrite a result, backup restored a database with no evidence
table, the synchronous analyze route bypassed the store, a contributor could
sign a hypothesis as someone else, and Compose appended its command to the
image ENTRYPOINT). They pass after the corrections. No Docker daemon, serial
port, or firmware command is used here.
"""

import base64
import hashlib
import json
import os
import socket
import sqlite3
import subprocess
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

import hopdiag_log_analyze as HA  # noqa: E402
import server  # noqa: E402
from store import Store, StoreError  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def call(port, token, method, path, payload=None, token_header="X-HDNG-Token"):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {}
    if token:
        headers[token_header] = token
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            raw = res.read()
            ctype = res.headers.get("Content-Type", "")
            body = json.loads(raw.decode("utf-8")) if b"json" in ctype.encode("latin1") or raw[:1] in (b"{", b"[") else raw
            return res.status, body
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            body = {"error": raw.decode("utf-8", "replace")}
        return exc.code, body


def p2_001():
    root = tempfile.mkdtemp(prefix="p2-001-")
    store = Store(root, queue_limit=1, lease_s=30)
    body = b"cancel-me"
    digest = hashlib.sha256(body).hexdigest()
    evidence = store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
    job = store.enqueue(evidence["id"])
    owned = store.claim()
    job_id, _attempt = owned
    store.request_cancel(job_id)
    store.db.execute("UPDATE jobs SET lease_until='2000-01-01T00:00:00Z' WHERE id=?", (job_id,))
    store.db.commit()
    store.recover_abandoned()
    recovered = store.get_job(job_id)
    check(recovered["status"] == "cancelled", "P2-001 an abandoned cancelled job becomes cancelled, not queued")
    try:
        nxt = store.enqueue(evidence["id"])
    except StoreError as exc:
        nxt = exc
    check(not isinstance(nxt, StoreError) and nxt["status"] == "queued",
          "P2-001 a cancelled abandoned job does not keep the queue slot")
    store.close()


def p2_002():
    root = tempfile.mkdtemp(prefix="p2-002-")
    store = Store(root, lease_s=30)
    body = b"attempt-bytes"
    digest = hashlib.sha256(body).hexdigest()
    evidence = store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
    job = store.enqueue(evidence["id"])
    job_id, attempt_a = store.claim()
    check(job_id == job["id"] and attempt_a, "P2-002 claim returns a job id and an attempt id")
    store.db.execute("UPDATE jobs SET lease_until='2000-01-01T00:00:00Z' WHERE id=?", (job_id,))
    store.db.commit()
    store.recover_abandoned()
    _again, attempt_b = store.claim()
    check(attempt_b and attempt_b != attempt_a, "P2-002 a new worker gets a different attempt id")
    stale = store.finish(job_id, {"ok": True, "report": "stale worker"}, attempt_a)
    owned = store.get_job(job_id)
    check(stale is False and owned["status"] == "running" and owned["attempt_id"] == attempt_b,
          "P2-002 a stale worker cannot submit a result for the new attempt")
    check(store.heartbeat(job_id, attempt_a) is False, "P2-002 a stale worker cannot extend the new lease")
    store.finish(job_id, {"ok": False, "report": "owner"}, attempt_b)
    store.finish_error(job_id, "stale overwrite", attempt_id=attempt_a)
    final = store.get_job(job_id)
    check(final["status"] == "failed" and final.get("error") != "stale overwrite",
          "P2-002 a stale worker cannot overwrite a terminal state")
    store.close()


def p2_003():
    root = tempfile.mkdtemp(prefix="p2-003-")
    store = Store(root)
    body = b"backup-bytes"
    digest = hashlib.sha256(body).hexdigest()
    evidence = store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {"keep": True}, "ada", "ada")
    archive = os.path.join(root, "lab.tar")
    backed = subprocess.run(["sh", os.path.join(HOSTED, "backup.sh"), root, archive], capture_output=True, text=True)
    dest = tempfile.mkdtemp(prefix="p2-003-rest-")
    restored = subprocess.run(["sh", os.path.join(HOSTED, "restore.sh"), archive, dest], capture_output=True, text=True)
    table_ok = False
    rows = []
    try:
        db = sqlite3.connect(os.path.join(dest, "lab.sqlite"))
        rows = list(db.execute("SELECT id, sha256 FROM evidence"))
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        table_ok = integrity == "ok"
    except sqlite3.OperationalError:
        table_ok = False
    blob_path = os.path.join(dest, "blobs", digest)
    blob_ok = os.path.isfile(blob_path) and hashlib.sha256(open(blob_path, "rb").read()).hexdigest() == digest
    check(backed.returncode == 0 and restored.returncode == 0 and table_ok and rows == [(evidence["id"], digest)] and blob_ok,
          "P2-003 backup and restore keep the evidence table and the original blob")
    store.close()


def p2_004():
    root = tempfile.mkdtemp(prefix="p2-004-")
    httpd = server.serve(root, "review-token", port=0, with_worker=False, auth_mode="token",
                         max_bytes=1000, max_store_bytes=16, queue_limit=1, timeout_s=30)
    port = httpd.server_address[1]
    payload = b"0123456789abcdef-EXTRA"
    status, body = call(port, "review-token", "POST", "/api/hopdiag-log/analyze", {
        "filename": "cap.lines",
        "content_b64": base64.b64encode(payload).decode("ascii"),
        "confirm": HA.CONFIRM,
    })
    side = os.path.join(root, "hopdiag-log-originals")
    check(status == 507 and not os.path.isdir(side) and body.get("ok") is False,
          "P2-004 analyze refuses a capture the evidence store will not accept")
    small = b"tiny"
    status, admitted = call(port, "review-token", "POST", "/api/evidence", {
        "filename": "one.lines",
        "content_b64": base64.b64encode(small).decode("ascii"),
        "confirm": HA.CONFIRM,
        "transport": "replay",
        "evidence_class": "replay",
    })
    check(status == 200 and admitted.get("sha256") == hashlib.sha256(small).hexdigest(),
          "P2-004 a capture inside the store cap is admitted")
    status, queued = call(port, "review-token", "POST", "/api/jobs", {
        "evidence_id": admitted["id"], "confirm": HA.CONFIRM,
    })
    check(status == 202, "P2-004 the first job is queued")
    status, blocked = call(port, "review-token", "POST", "/api/hopdiag-log/analyze", {
        "filename": "two.lines",
        "content_b64": base64.b64encode(b"next").decode("ascii"),
        "confirm": HA.CONFIRM,
    })
    check(status == 429 and not os.path.isdir(side),
          "P2-004 analyze does not run outside the queue when the queue is full")
    httpd.lab.close()
    httpd.shutdown()

    env_root = tempfile.mkdtemp(prefix="p2-004-env-")
    env = os.environ.copy()
    env.update({
        "HOSTED_ROOT": env_root,
        "HOSTED_BIND": "127.0.0.1",
        "HOSTED_PORT": "0",
        "HOSTED_AUTH": "dev-token",
        "HOSTED_TOKEN": "env-token",
        "HOSTED_MAX_STORE_BYTES": "16",
        "HOSTED_MAX_BYTES": "1000",
        "HOSTED_QUEUE_LIMIT": "8",
    })
    proc = subprocess.Popen(
        [sys.executable, os.path.join(HOSTED, "server.py"), "--no-worker"],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        line = proc.stdout.readline()
        port_text = line.rsplit(":", 1)[-1]
        env_port = int("".join(ch for ch in port_text if ch.isdigit()))
        status, _body = call(env_port, "env-token", "POST", "/api/evidence", {
            "filename": "big.lines",
            "content_b64": base64.b64encode(b"0123456789abcdefEXTRA").decode("ascii"),
            "confirm": HA.CONFIRM,
            "transport": "replay",
            "evidence_class": "replay",
        })
        check(status == 507, "P2-004 HOSTED_MAX_STORE_BYTES is enforced by the server process")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def p2_005():
    root = tempfile.mkdtemp(prefix="p2-005-")
    httpd = server.serve(root, "", port=0, auth_mode="local", with_worker=False,
                         bootstrap=("admin", "admin-password-1"))
    port = httpd.server_address[1]

    def login(username, password):
        status, session = call(port, None, "POST", "/api/login",
                               {"username": username, "password": password}, token_header="Authorization")
        # login does not use the token header; call() only sets it when token is not None
        return status, session

    status, session = call(port, None, "POST", "/api/login",
                           {"username": "admin", "password": "admin-password-1"}, token_header="X-Return-Token")
    # The helper cannot send X-Return-Token and Bearer together. Do it directly.
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/login" % port,
        data=b'{"username":"admin","password":"admin-password-1"}',
        headers={"Content-Type": "application/json", "X-Return-Token": "1"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        admin = json.loads(res.read().decode("utf-8"))
    admin_token = admin["token"]

    def bearer(token, method, path, payload=None):
        return call(port, "Bearer " + token, method, path, payload, token_header="Authorization")

    status, ada = bearer(admin_token, "POST", "/api/accounts",
                         {"username": "ada", "password": "contributor-1", "role": "contributor"})
    status, bea = bearer(admin_token, "POST", "/api/accounts",
                         {"username": "bea", "password": "researcher-1", "role": "researcher"})
    check(ada.get("role") == "contributor" and bea.get("role") == "researcher", "P2-005 accounts exist")
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/login" % port,
        data=b'{"username":"ada","password":"contributor-1"}',
        headers={"Content-Type": "application/json", "X-Return-Token": "1"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        ada_token = json.loads(res.read().decode("utf-8"))["token"]
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/login" % port,
        data=b'{"username":"bea","password":"researcher-1"}',
        headers={"Content-Type": "application/json", "X-Return-Token": "1"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        bea_token = json.loads(res.read().decode("utf-8"))["token"]
    status, denied = bearer(ada_token, "POST", "/api/agent/invoke", {
        "tool": "record_hypothesis",
        "arguments": {"statement": "spoofed", "contributor": "bea"},
    })
    check(status == 403, "P2-005 a contributor cannot record a hypothesis")
    status, mcp_denied = bearer(ada_token, "POST", "/api/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "record_hypothesis", "arguments": {"statement": "spoofed", "contributor": "bea"}},
    })
    check(mcp_denied.get("error", {}).get("code") == 403, "P2-005 MCP refuses the same call")
    status, recorded = bearer(bea_token, "POST", "/api/agent/invoke", {
        "tool": "record_hypothesis",
        "arguments": {"statement": "mode A is reproducible", "contributor": "ada", "protocol_family": "hopdiag"},
    })
    result = recorded.get("result") or {}
    check(status == 200 and result.get("author_username") == "bea" and result.get("described_as") == "ada"
          and result.get("contributor") == "bea",
          "P2-005 attribution is the authenticated account, not the supplied name")
    status, spoofed = bearer(ada_token, "POST", "/api/evidence", {
        "filename": "ada.lines",
        "content_b64": base64.b64encode(b"owned-bytes").decode("ascii"),
        "confirm": HA.CONFIRM,
        "transport": "replay",
        "evidence_class": "contributor",
        "contributor": "bea",
    })
    manifest = {}
    if isinstance(spoofed.get("manifest_json"), str):
        manifest = json.loads(spoofed["manifest_json"])
    check(status == 200 and spoofed.get("contributor") == "ada" and spoofed.get("owner_id")
          and manifest.get("described_contributor") == "bea" and manifest.get("owner") == "ada",
          "P2-005 evidence attribution stays with the authenticated contributor")
    httpd.lab.close()
    httpd.shutdown()


def p2_006():
    dockerfile = open(os.path.join(HOSTED, "Dockerfile"), encoding="utf-8").read()
    compose = open(os.path.join(HOSTED, "docker-compose.yml"), encoding="utf-8").read()
    entry = [line.strip() for line in dockerfile.splitlines() if line.startswith("ENTRYPOINT")]
    check(not entry, "P2-006 the image has no ENTRYPOINT that would swallow Compose commands")
    check("CMD [" in dockerfile and "server.py" in dockerfile and "/var/lib/protocol-lab" in dockerfile
          and "chown" in dockerfile and "10001" in dockerfile,
          "P2-006 the image starts the server by default and prepares a data directory for uid 10001")
    check('"/opt/lab/hopdiag-ng/hosted/server.py", "--no-worker"' in compose
          and '"/opt/lab/hopdiag-ng/hosted/worker.py"' in compose,
          "P2-006 Compose starts the API without a worker and starts the worker as its own process")
    check("disable: true" in compose, "P2-006 the worker does not inherit the API healthcheck")
    script = os.path.join(HOSTED, "compose-smoke.sh")
    text = open(script, encoding="utf-8").read()
    check(os.access(script, os.X_OK) and "docker compose" in text and "/api/evidence" in text
          and "cancel" in text and "backup.sh" in text and "Nothing was built" in text,
          "P2-006 the Compose smoke script covers auth, evidence, cancel, and backup")


def main():
    for fn in (p2_001, p2_002, p2_003, p2_004, p2_005, p2_006):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            check(False, "%s raised %s: %s" % (fn.__name__, type(exc).__name__, exc))
    print("PHASE2 REVIEW " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
