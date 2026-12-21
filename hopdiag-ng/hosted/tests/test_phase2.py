#!/usr/bin/env python3
"""Adversarial checks for accounts, jobs, blobs and backup. No Docker and no hardware."""

import base64
import hashlib
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
APP = os.path.abspath(os.path.join(HOSTED, "..", "app"))
sys.path.insert(0, HOSTED)
sys.path.insert(0, APP)

import auth  # noqa: E402
import hopdiag_log_analyze as HA  # noqa: E402
import pgstore  # noqa: E402
import server  # noqa: E402
from store import Store  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def call(port, token, method, path, payload=None, extra=None):
    data = None if payload is None else __import__("json").dumps(payload).encode("utf-8")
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
            return res.status, __import__("json").loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = __import__("json").loads(raw.decode("utf-8"))
        except Exception:
            body = {"error": raw.decode("utf-8", "replace")}
        return exc.code, body


import urllib.error  # noqa: E402


def main():
    root = tempfile.mkdtemp(prefix="phase2-")
    store = Store(root, max_store_bytes=64, lease_s=30)
    body = b"same-bytes"
    digest = hashlib.sha256(body).hexdigest()
    clocks = {"browser_monotonic_ms": 1, "browser_unix_ms": 2}
    manifest = {"capture_sha256": digest}
    first = store.add_evidence(digest, "a.lines", body, "replay", "contributor", clocks, manifest, "ada", "owner-a")
    second = store.add_evidence(digest, "b.lines", body, "web-serial", "contributor", clocks, {"who": "bea"}, "bea", "owner-b")
    check(first["id"] != second["id"], "identical bytes keep distinct submission ids")
    check(first["contributor"] == "ada" and store.get_evidence(first["id"])["contributor"] == "ada",
          "a second submission does not erase the first contributor")
    names = [name for name in os.listdir(store.blob_dir) if not name.endswith(".tmp")]
    check(names == [digest] and open(os.path.join(store.blob_dir, digest), "rb").read() == body,
          "the blob is stored once")
    open(os.path.join(store.blob_dir, digest + ".leftover.tmp"), "wb").write(b"partial")
    store.sweep_partial_blobs()
    check(not os.path.exists(os.path.join(store.blob_dir, digest + ".leftover.tmp")), "a partial upload is not kept")
    open(os.path.join(store.blob_dir, digest), "wb").write(b"corrupt")
    try:
        store.read_blob(digest)
        check(False, "corrupt stored bytes are refused")
    except Exception as exc:
        check("do not match" in str(exc), "corrupt stored bytes are refused")
    try:
        store.export_zip(os.path.join(root, "bad.zip"))
        check(False, "export refuses a corrupt blob")
    except Exception as exc:
        check("do not match" in str(exc), "export refuses a corrupt blob")
    open(os.path.join(store.blob_dir, digest), "wb").write(body)
    oversized = b"x" * 80
    try:
        store.add_evidence(hashlib.sha256(oversized).hexdigest(), "c.lines", oversized, "replay", "contributor", clocks, manifest, "ada", "owner-a")
        check(False, "a full store stores nothing")
    except Exception as exc:
        check(getattr(exc, "status", 0) == 507, "a full store stores nothing")

    job = store.enqueue(first["id"])
    other = Store(root, max_store_bytes=64, lease_s=30)
    claimed = []

    def take(db):
        claimed.append(db.claim())

    threads = [threading.Thread(target=take, args=(store,)), threading.Thread(target=take, args=(other,))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    ids = [item[0] if item else None for item in claimed]
    check(ids.count(job["id"]) == 1 and ids.count(None) == 1,
          "two connections claim one queued job only once")
    running = store.get_job(job["id"])
    check(running["status"] == "running", "the claimed job is running")
    store.request_cancel(job["id"])
    store.finish(job["id"], {"ok": True, "report": "should not win"}, running["attempt_id"])
    check(store.get_job(job["id"])["status"] == "cancelled", "cancel requested before finish stays cancelled")
    fresh = store.enqueue(second["id"])
    owned = store.claim()
    store.finish(fresh["id"], {"ok": False, "report": "CROSS-CHECK FAIL"}, owned[1])
    check(store.get_job(fresh["id"])["status"] == "failed", "a false analyzer result is not success")
    abandoned = store.enqueue(first["id"])
    store.db.execute(
        "UPDATE jobs SET status='running', lease_until='2000-01-01T00:00:00Z', recover_count=0, started=? WHERE id=?",
        ("2000-01-01T00:00:00Z", abandoned["id"]),
    )
    store.db.commit()
    check(store.recover_abandoned() == 1 and store.get_job(abandoned["id"])["status"] == "queued",
          "an expired worker lease requeues the job")
    store.db.execute("UPDATE jobs SET status='running', lease_until=NULL, recover_count=2 WHERE id=?", (abandoned["id"],))
    store.db.commit()
    check(store.recover_abandoned() == 1 and store.get_job(abandoned["id"])["status"] == "failed",
          "a job abandoned twice is failed, not success")

    import jobs as jobmod
    boom = Store(tempfile.mkdtemp(prefix="phase2-boom-"))
    payload = b"boom-bytes"
    digest_b = hashlib.sha256(payload).hexdigest()
    ev = boom.add_evidence(digest_b, "boom.lines", payload, "replay", "contributor", {}, {}, "ada", "owner")
    missing = boom.enqueue(ev["id"])
    os.remove(os.path.join(boom.blob_dir, digest_b))
    ran = jobmod.drain(boom, 5)
    missed = boom.get_job(missing["id"])
    check(ran == 1 and missed["status"] == "failed" and "missing" in missed["error"] and "success" not in missed["status"],
          "a missing blob fails the job and the worker continues")
    ev2 = boom.add_evidence(digest_b, "again.lines", payload, "replay", "contributor", {}, {}, "ada", "owner")
    second = boom.enqueue(ev2["id"])
    original_get = boom.get_job

    def explode(job_id):
        if job_id == second["id"]:
            raise RuntimeError("database exploded")
        return original_get(job_id)

    boom.get_job = explode
    ran = jobmod.drain(boom, 5)
    boom.get_job = original_get
    exploded = original_get(second["id"])
    check(ran == 1 and exploded["status"] == "failed" and "RuntimeError" in (exploded["error"] or ""),
          "a non-analyzer exception fails the job instead of killing the worker")
    third = boom.enqueue(ev2["id"])
    ran = jobmod.drain(boom, 5)
    check(ran == 1 and boom.get_job(third["id"])["status"] in ("failed", "succeeded", "cancelled"),
          "the next job is still claimed after an earlier job exception")

    ui = open(os.path.join(APP, "ui.html"), encoding="utf-8").read()
    open_at = ui.find("port.open(")
    guard = ui.rfind("baud===1200", 0, open_at)
    check(guard != -1 and "Nothing was opened" in ui[guard:open_at],
          "Web Serial refuses 1200 baud before the port is opened")

    proc = subprocess.run(
        [sys.executable, "-c", "import sys; sys.stdout.write('x'*200000); sys.stderr.write('y'*100000)"],
        capture_output=True,
    )
    spawned = HA._spawn([sys.executable, "-c", "import sys; sys.stdout.write('x'*200000); sys.stderr.write('y'*100000)"],
                        timeout_s=20, cancel=lambda: False)
    check(spawned.returncode == 0 and len(spawned.stdout) == 200000 and len(spawned.stderr) == 100000,
          "a large analyzer report cannot stall the pipe")
    check(proc.returncode == 0, "the pipe fixture itself exits 0")

    legacy = tempfile.mkdtemp(prefix="phase2-legacy-")
    db = sqlite3.connect(os.path.join(legacy, "lab.sqlite"))
    db.execute("CREATE TABLE evidence (id TEXT PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE, filename TEXT, size INTEGER, transport TEXT, evidence_class TEXT, class_is_operator_label INTEGER, clocks_json TEXT, manifest_json TEXT, contributor TEXT, created TEXT)")
    db.execute("INSERT INTO evidence VALUES ('old','aa','f',1,'replay','replay',1,'{}','{}','old','2000-01-01T00:00:00Z')")
    db.commit()
    db.close()
    upgraded = Store(legacy)
    payload = b"z"
    again = upgraded.add_evidence(hashlib.sha256(payload).hexdigest(), "n.lines", payload, "replay", "replay", {}, {}, "new", "owner")
    rows = upgraded.list_evidence()
    check(len(rows) == 2 and {row["id"] for row in rows} >= {"old", again["id"]},
          "an older unique-hash database keeps both submissions after migration")

    archive = os.path.join(root, "lab.tar")
    backed = subprocess.run(["sh", os.path.join(HOSTED, "backup.sh"), root, archive], capture_output=True, text=True)
    dest = tempfile.mkdtemp(prefix="phase2-restore-")
    restored = subprocess.run(["sh", os.path.join(HOSTED, "restore.sh"), archive, dest], capture_output=True, text=True)
    check(backed.returncode == 0 and restored.returncode == 0 and open(os.path.join(dest, "blobs", digest), "rb").read() == body,
          "backup and restore return the original blob")
    again_restore = subprocess.run(["sh", os.path.join(HOSTED, "restore.sh"), archive, dest], capture_output=True, text=True)
    check(again_restore.returncode != 0 and "Nothing was restored" in again_restore.stderr, "restore refuses to overwrite")

    try:
        server.serve(tempfile.mkdtemp(prefix="phase2-bind-"), "token", host="0.0.0.0", port=0, auth_mode="token")
        check(False, "shared-token mode refuses a public bind")
    except RuntimeError as exc:
        check("Nothing was started" in str(exc), "shared-token mode refuses a public bind")
    try:
        auth.external_provider("entra")
        check(False, "Entra without an adapter is refused")
    except auth.AuthError as exc:
        check("not connected" in str(exc) and "shared development token was not enabled" in str(exc),
              "Entra without an adapter is refused")
    try:
        pgstore.probe("postgresql://lab:lab@127.0.0.1:1/none")
        check(False, "an unreachable Postgres URL is refused")
    except pgstore.PostgresUnavailable as exc:
        check("SQLite was not used as a substitute" in str(exc), "an unreachable Postgres URL is refused")
    schema = open(os.path.join(HOSTED, "schema.postgres.sql"), encoding="utf-8").read()
    check("CREATE TABLE IF NOT EXISTS blobs" in schema and "ON CONFLICT" not in schema and "bytea" not in schema,
          "Postgres schema dedups blobs and does not embed captures")
    check("ON CONFLICT" not in pgstore.INSERT_EVIDENCE, "a Postgres submission insert does not collapse provenance")

    httpd = server.serve(tempfile.mkdtemp(prefix="phase2-auth-"), "", port=0, auth_mode="local", with_worker=False,
                         bootstrap=("admin", "admin-password-1"))
    port = httpd.server_address[1]
    page = urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=10).read().decode("utf-8")
    check("admin-password-1" not in page and 'const TOKEN="";' in page, "the hosted page does not embed a password or API token")
    status, bad = call(port, None, "POST", "/api/login", {"username": "admin", "password": "wrong-password"})
    check(status == 401, "a wrong password is rejected")
    for _ in range(8):
        call(port, None, "POST", "/api/login", {"username": "admin", "password": "wrong-password"})
    status, limited = call(port, None, "POST", "/api/login", {"username": "admin", "password": "wrong-password"})
    check(status == 429, "repeated sign-in attempts are rate limited")
    httpd.lab.limiter.clear("127.0.0.1|admin")
    status, session = call(port, None, "POST", "/api/login", {"username": "admin", "password": "admin-password-1"},
                           extra={"X-Return-Token": "1"})
    check(status == 200 and session["role"] == "admin" and session.get("token"), "an administrator can sign in")
    token = session["token"]
    status, created = call(port, token, "POST", "/api/accounts",
                           {"username": "ada", "password": "contributor-1", "role": "contributor"})
    status, researcher = call(port, token, "POST", "/api/accounts",
                              {"username": "bea", "password": "researcher-1", "role": "researcher"})
    check(status == 201 and created["role"] == "contributor" and researcher["role"] == "researcher",
          "an administrator can create limited accounts")
    status, ada = call(port, None, "POST", "/api/login", {"username": "ada", "password": "contributor-1"},
                       extra={"X-Return-Token": "1"})
    ada_token = ada["token"]
    trial = b"H,1,1,hopdiag,3.1,8,1,0,0,0*00\n"
    # not a valid capture; we only need stored bytes and a refused analysis authorization
    status, evidence = call(port, ada_token, "POST", "/api/evidence", {
        "filename": "ada.lines", "content_b64": base64.b64encode(body).decode("ascii"),
        "confirm": HA.CONFIRM, "transport": "replay", "evidence_class": "contributor",
    })
    check(status == 200 and evidence["sha256"] == digest, "a contributor can submit evidence after the exact consent sentence")
    status, denied = call(port, ada_token, "GET", "/api/export")
    check(denied.get("ok") is False and status == 403, "a contributor cannot export the lab")
    status, audit = call(port, ada_token, "GET", "/api/audit")
    check(status == 403, "a contributor cannot read the audit log")
    status, admin_audit = call(port, token, "GET", "/api/audit")
    check(status == 200 and any(row["action"] == "submit-evidence" for row in admin_audit["audit"]),
          "an administrator can see the submission audit")
    status, listed = call(port, ada_token, "GET", "/api/evidence")
    check(status == 200 and len(listed["evidence"]) == 1, "a contributor sees only their own evidence")
    status, bea = call(port, None, "POST", "/api/login", {"username": "bea", "password": "researcher-1"},
                       extra={"X-Return-Token": "1"})
    status, seen = call(port, bea["token"], "GET", "/api/evidence")
    check(any(item["id"] == evidence["id"] for item in seen["evidence"]), "a researcher can see submitted evidence")
    status, hidden = call(port, None, "POST", "/api/login", {"username": "ada", "password": "contributor-1"},
                          extra={"X-Return-Token": "1"})
    other = server.serve(tempfile.mkdtemp(prefix="phase2-cookie-"), "", port=0, auth_mode="local", with_worker=False,
                         bootstrap=("admin", "admin-password-1"))
    # cookie CSRF: login via urllib without auto cookie, then replay cookie without the header
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/login" % other.server_address[1],
        data=b'{"username":"admin","password":"admin-password-1"}',
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        cookie = res.headers.get("Set-Cookie", "").split(";", 1)[0]
        csrf_body = __import__("json").loads(res.read().decode("utf-8"))
    bare = urllib.request.Request(
        "http://127.0.0.1:%d/api/accounts" % other.server_address[1],
        data=b'{"username":"nope","password":"contributor-1","role":"contributor"}',
        headers={"Content-Type": "application/json", "Cookie": cookie}, method="POST",
    )
    try:
        urllib.request.urlopen(bare, timeout=10)
        check(False, "a cookie request without the CSRF header is blocked")
    except urllib.error.HTTPError as exc:
        check(exc.code == 403 and b"cross-site" in exc.read(), "a cookie request without the CSRF header is blocked")
    check("password" not in csrf_body or "admin-password" not in str(csrf_body), "login does not echo the password")
    status, report = call(port, token, "POST", "/api/agent/invoke", {
        "tool": "evidence_report", "arguments": {"job_id": "missing"},
    })
    check(status == 404 or report.get("ok") is False, "a missing job is not turned into a report")
    status, serial = call(port, token, "POST", "/api/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                            "params": {"name": "open_serial", "arguments": {}}})
    check(serial["error"]["code"] == 403, "the mcp endpoint refuses a serial tool")
    status, tools = call(port, token, "POST", "/api/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    check(all(item["serial"] is False for item in tools["result"]["tools"]), "mcp tools are not serial tools")

    safety = server.serve(tempfile.mkdtemp(prefix="phase2-safety-"), "safety-token", port=0,
                          with_worker=False, auth_mode="token", max_export_bytes=8)
    sport = safety.server_address[1]

    def raw_status(request):
        sock = socket.create_connection(("127.0.0.1", sport), 5)
        try:
            sock.sendall(request)
            sock.settimeout(2)
            data = b""
            try:
                while b"\r\n" not in data:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            except socket.timeout:
                pass
        finally:
            sock.close()
        return data.split(b"\r\n", 1)[0]

    check(b" 400 " in raw_status(
        b"POST /api/login HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: -1\r\nConnection: close\r\n\r\n"),
          "a negative Content-Length is rejected")
    check(b" 400 " in raw_status(
        b"POST /api/login HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: nope\r\nConnection: close\r\n\r\n"),
          "a non-numeric Content-Length is rejected")
    foreign = urllib.request.Request("http://127.0.0.1:%d/api/health" % sport, headers={"Host": "evil.example"})
    try:
        urllib.request.urlopen(foreign, timeout=5)
        check(False, "a foreign Host is rejected")
    except urllib.error.HTTPError as exc:
        check(exc.code == 421, "a foreign Host is rejected")
    foreign_page = urllib.request.Request("http://127.0.0.1:%d/" % sport, headers={"Host": "evil.example"})
    try:
        urllib.request.urlopen(foreign_page, timeout=5)
        check(False, "a foreign Host cannot load the page")
    except urllib.error.HTTPError as exc:
        check(exc.code == 421, "a foreign Host cannot load the page")
    token_header = {"X-HDNG-Token": "safety-token"}
    status, state = call(sport, None, "GET", "/api/state", extra=token_header)
    check(status == 200 and "root" not in state, "state does not disclose the storage path")
    nested = {"confirm": HA.CONFIRM}
    cursor = nested
    for _ in range(40):
        cursor["n"] = {}
        cursor = cursor["n"]
    status, deep = call(sport, None, "POST", "/api/evidence", nested, extra=token_header)
    check(status == 400 and "nested" in deep.get("error", ""), "deeply nested JSON is rejected")
    status, stored = call(sport, None, "POST", "/api/evidence", {
        "filename": "cap.lines", "content_b64": base64.b64encode(b"0123456789abcdef").decode("ascii"),
        "confirm": HA.CONFIRM, "transport": "replay", "evidence_class": "replay",
    }, extra=token_header)
    check(status == 200 and bool(stored.get("sha256")), "evidence is stored before the export cap is applied")
    status, exported = call(sport, None, "GET", "/api/export", extra=token_header)
    check(isinstance(exported, dict) and exported.get("ok") is False and status == 413,
          "an export over the byte cap is refused")
    before = {name for name in os.listdir(tempfile.gettempdir()) if name.startswith("hosted-export-")}
    roomy = server.serve(tempfile.mkdtemp(prefix="phase2-export-"), "export-token", port=0,
                         with_worker=False, auth_mode="token")
    rport = roomy.server_address[1]
    export_header = {"X-HDNG-Token": "export-token"}
    call(rport, None, "POST", "/api/evidence", {
        "filename": "cap.lines", "content_b64": base64.b64encode(b"ok").decode("ascii"),
        "confirm": HA.CONFIRM, "transport": "replay", "evidence_class": "replay",
    }, extra=export_header)
    codes = []
    for _ in range(3):
        req = urllib.request.Request("http://127.0.0.1:%d/api/export" % rport, headers=export_header)
        with urllib.request.urlopen(req, timeout=30) as res:
            res.read()
            codes.append(res.status)
    after = {name for name in os.listdir(tempfile.gettempdir()) if name.startswith("hosted-export-")}
    check(codes == [200, 200, 200] and not (after - before), "three exports succeed and leave no temporary directory")

    httpd.lab.close()
    httpd.shutdown()
    other.lab.close()
    other.shutdown()
    safety.lab.close()
    safety.shutdown()
    roomy.lab.close()
    roomy.shutdown()
    print("PHASE2 " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
