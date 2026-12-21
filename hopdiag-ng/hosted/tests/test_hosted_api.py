#!/usr/bin/env python3
"""API tests for the hosted lab. No Docker, no serial port, no hardware."""

import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
REPO = os.path.abspath(os.path.join(HOSTED, "..", ".."))
sys.path.insert(0, HOSTED)
sys.path.insert(0, os.path.join(REPO, "hopdiag-ng", "host", "tests"))

import server  # noqa: E402
import transport  # noqa: E402
import hopdiag_log_analyze as HA  # noqa: E402
import test_hopdiag_log_analyze as direct_test  # noqa: E402

CONFIRM = HA.CONFIRM
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def call(port, token, method, path, payload=None, timeout=60):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {}
    if token:
        headers["X-HDNG-Token"] = token
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
            ctype = res.headers.get("Content-Type", "")
            body = raw if "json" not in ctype else json.loads(raw.decode("utf-8"))
            return res.status, body
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            body = raw
        return exc.code, body


def main():
    reader = io.BytesIO(b"abc")
    native = transport.NativeSerialReader(reader)
    check(native.read(2) == b"ab" and native.commands_enabled is False, "native reader is read-only bytes")
    try:
        native.write(b"no")
        check(False, "native reader refuses a write")
    except transport.TransportError:
        check(True, "native reader refuses a write")
    sim = transport.SimInstrument(b"fixture-bytes")
    check(sim.read(20) == b"fixture-bytes" and sim.evidence_class == "fixture", "simulated instrument replays fixture bytes")

    compose = open(os.path.join(HOSTED, "docker-compose.yml"), encoding="utf-8").read()
    overlay = open(os.path.join(HOSTED, "docker-compose.postgres.yml"), encoding="utf-8").read()
    check("docker.sock" not in compose and "gpus:" not in compose, "compose does not mount the docker socket or request a GPU")
    check('profiles: ["postgres"]' in overlay and "${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD}" in overlay
          and "POSTGRES_PASSWORD" not in compose,
          "PostgreSQL is an optional overlay and still requires a password")
    schema = open(os.path.join(HOSTED, "schema.postgres.sql"), encoding="utf-8").read()
    check("CREATE TABLE IF NOT EXISTS evidence" in schema and "bytea" not in schema, "Postgres schema keeps captures out of rows")
    hosted_src = "\n".join(open(os.path.join(HOSTED, name), encoding="utf-8").read() for name in ("server.py", "jobs.py", "worker.py", "transport.py"))
    check("serial.Serial" not in hosted_src, "the hosted service does not construct a serial port")

    trial = open(os.path.join(REPO, "hopdiag-ng", "host", "tests", "data", "hopdiag_one_trial.lines"), "rb").read()
    trial_sha = hashlib.sha256(trial).hexdigest()
    root = tempfile.mkdtemp(prefix="hosted-api-")
    httpd = server.serve(root, "token", port=0, with_worker=False, timeout_s=60)
    port = httpd.server_address[1]
    try:
        status, health = call(port, None, "GET", "/api/health")
        check(status == 200 and health["commands_enabled"] is False and health["hardware_validated"] is False,
              "health is read-only and unauthenticated")
        status, denied = call(port, None, "GET", "/api/state")
        check(status == 403, "the API requires the page token")
        status, spec = call(port, "token", "GET", "/api/sim-fixture")
        raw = base64.b64decode(spec["content_b64"])
        check(status == 200 and spec["evidence_class"] == "fixture" and raw == trial and spec["sha256"] == trial_sha,
              "the simulated instrument is the labeled one-trial fixture")

        status, mismatch = call(port, "token", "POST", "/api/evidence", {
            "filename": "x.lines", "content_b64": base64.b64encode(trial).decode("ascii"),
            "confirm": CONFIRM, "transport": "replay", "evidence_class": "replay",
            "declared_sha256": "0" * 64,
        })
        check(status == 400 and "Nothing was stored" in mismatch["error"] and not os.path.exists(os.path.join(root, "blobs", trial_sha)),
              "a declared hash that does not match stores nothing")

        status, evidence = call(port, "token", "POST", "/api/evidence", {
            "filename": "sim-instrument.lines", "content_b64": base64.b64encode(trial).decode("ascii"),
            "confirm": CONFIRM, "transport": "sim", "evidence_class": "fixture",
            "declared_sha256": trial_sha,
            "clocks": {"browser_monotonic_ms": 1.5, "browser_unix_ms": 10},
        })
        check(status == 200 and evidence["sha256"] == trial_sha and open(os.path.join(root, "blobs", trial_sha), "rb").read() == trial,
              "authorized evidence preserves the original bytes")
        status, job = call(port, "token", "POST", "/api/jobs", {"evidence_id": evidence["id"], "confirm": "no"})
        check(status == 400 and "explicit authorization" in job["error"], "a job without the authorization sentence is refused")
        status, job = call(port, "token", "POST", "/api/jobs", {"evidence_id": evidence["id"], "confirm": CONFIRM})
        check(status == 202 and job["status"] == "queued", "an authorized job is queued")
        import jobs as jobmod
        ran = jobmod.drain(httpd.lab.store, 60)
        check(ran == 1, "the worker runs the queued job")
        status, done = call(port, "token", "GET", "/api/jobs/" + job["id"])
        check(done["status"] == "succeeded" and done["result"]["ok"] is True and done["result"]["build"] == "3.1",
              "the hosted job selects the 3.1 analyzer")
        check(done["result"]["deployment"] == "hosted-python" and done["result"]["capture_sha256"] == trial_sha,
              "the hosted result names its deployment and the original hash")
        code, report = direct_test.direct(os.path.join(REPO, done["result"]["tool"]), trial.decode("utf-8"))
        check(code == done["result"]["exitCode"] == 0 and direct_test.normalize(report) == direct_test.normalize(done["result"]["report"]),
              "the hosted report matches direct execution")

        failed = bytearray(trial)
        failed[failed.find(b"*52")] = ord("0")
        status, bad_evidence = call(port, "token", "POST", "/api/evidence", {
            "filename": "bad-trial.lines", "content_b64": base64.b64encode(bytes(failed)).decode("ascii"),
            "confirm": CONFIRM, "transport": "replay", "evidence_class": "fixture",
        })
        status, bad_job = call(port, "token", "POST", "/api/jobs", {"evidence_id": bad_evidence["id"], "confirm": CONFIRM})
        jobmod.drain(httpd.lab.store, 60)
        status, bad_done = call(port, "token", "GET", "/api/jobs/" + bad_job["id"])
        check(bad_done["status"] == "failed" and bad_done["result"]["ok"] is False and "ANALYZER CROSS-CHECK: FAIL" in bad_done["result"]["report"],
              "a nonzero analyzer exit stays a failed job even though a report exists")

        status, queued = call(port, "token", "POST", "/api/jobs", {"evidence_id": evidence["id"], "confirm": CONFIRM})
        status, cancelled = call(port, "token", "POST", "/api/jobs/%s/cancel" % queued["id"])
        check(cancelled["status"] == "cancelled", "a queued job can be cancelled before it starts")
        jobmod.drain(httpd.lab.store, 60)
        status, still = call(port, "token", "GET", "/api/jobs/" + queued["id"])
        check(still["status"] == "cancelled", "a cancelled job is not later marked successful")

        status, tools = call(port, "token", "GET", "/api/agent/tools")
        check(status == 200 and all(item["serial"] is False for item in tools["tools"]), "agent tools are not serial tools")
        status, refused = call(port, "token", "POST", "/api/agent/invoke", {"tool": "open_serial", "arguments": {}})
        check(status == 403 and "refused" in refused["error"], "an agent cannot open a serial port")
        status, proposed = call(port, "token", "POST", "/api/agent/invoke", {"tool": "propose_experiment", "arguments": {
            "name": "bad",
            "definition": {"format": "hdng-experiment-definition/1", "safety": {"receive_only": True},
                           "instrument_commands_used": ["tx start"], "factors": {"power_on_order": ["A"]}, "steps": []},
        }})
        check(status == 400 and proposed.get("ok") is False, "a proposal that is not receive-only is not stored")
        status, hypo = call(port, "token", "POST", "/api/agent/invoke", {"tool": "record_hypothesis", "arguments": {
            "statement": "mode A anchor is reproducible from W records", "protocol_family": "hopdiag",
        }})
        check(status == 200 and hypo["result"]["status"] == "proposed", "a hypothesis can be recorded without running hardware")

        status, exported = call(port, "token", "GET", "/api/export")
        archive = zipfile.ZipFile(io.BytesIO(exported))
        check(hashlib.sha256(archive.read("blobs/" + trial_sha)).hexdigest() == trial_sha, "export contains the original blob bytes")
    finally:
        httpd.lab.close()
        httpd.shutdown()
        shutil.rmtree(root, ignore_errors=True)

    tiny = tempfile.mkdtemp(prefix="hosted-limit-")
    httpd = server.serve(tiny, "token", port=0, with_worker=False, max_bytes=80)
    try:
        status, limited = call(httpd.server_address[1], "token", "POST", "/api/evidence", {
            "filename": "x.lines", "content_b64": base64.b64encode(trial).decode("ascii"),
            "confirm": CONFIRM, "transport": "replay", "evidence_class": "fixture",
        })
        check(status == 413, "an upload over the configured limit is refused")
    finally:
        httpd.lab.close()
        httpd.shutdown()
        shutil.rmtree(tiny, ignore_errors=True)

    split = tempfile.mkdtemp(prefix="hosted-worker-")
    httpd = server.serve(split, "token", port=0, with_worker=False)
    try:
        status, evidence = call(httpd.server_address[1], "token", "POST", "/api/evidence", {
            "filename": "sim-instrument.lines", "content_b64": base64.b64encode(trial).decode("ascii"),
            "confirm": CONFIRM, "transport": "sim", "evidence_class": "fixture",
        })
        status, job = call(httpd.server_address[1], "token", "POST", "/api/jobs", {"evidence_id": evidence["id"], "confirm": CONFIRM})
        proc = subprocess.run([sys.executable, os.path.join(HOSTED, "worker.py"), "--root", split, "--once", "--timeout", "60"],
                              capture_output=True, text=True, check=False)
        check(proc.returncode == 0 and "ran 1" in proc.stdout, "the separate worker process claims the job")
        status, done = call(httpd.server_address[1], "token", "GET", "/api/jobs/" + job["id"])
        check(done["status"] == "succeeded" and done["result"]["ok"] is True, "the separate worker's result is successful only when the analyzer exits 0")
    finally:
        httpd.lab.close()
        httpd.shutdown()
        shutil.rmtree(split, ignore_errors=True)

    # ---- integration review (takeover, PR #5): negative regressions for defects found and fixed
    import http.client, glob, store as S, jobs as J
    rev = tempfile.mkdtemp(prefix="hosted-review-")
    httpd = server.serve(rev, "token", port=0, with_worker=False)
    port = httpd.server_address[1]

    def raw(method, path, headers, body=b""):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for k, v in headers.items():
            c.putheader(k, v)
        c.endheaders(); c.send(body)
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, data

    try:
        st, page = raw("GET", "/", {"Host": "evil.example:%d" % port})
        check(st == 421 and b"token" not in page.lower().replace(b"tokens", b""), "DNS rebinding: a foreign Host never receives the page or its token")
        st, _ = raw("GET", "/api/health", {"Host": "attacker.test"})
        check(st == 421, "DNS rebinding: a foreign Host is refused on the API too")
        st, _ = raw("GET", "/api/health", {"Host": "localhost:%d" % port})
        check(st == 200, "loopback Host names are served")
        st, body = raw("POST", "/api/evidence", {"Host": "127.0.0.1", "X-HDNG-Token": "token", "Content-Length": "-1"})
        check(st == 400 and b"negative" in body, "a negative Content-Length is refused (no unbounded read)")
        st, body = raw("POST", "/api/evidence", {"Host": "127.0.0.1", "X-HDNG-Token": "token", "Content-Length": "abc"})
        check(st == 400, "a non-numeric Content-Length is a 400, not a 500")
        deep = b"[" * 100000 + b"]" * 100000
        st, body = raw("POST", "/api/jobs", {"Host": "127.0.0.1", "X-HDNG-Token": "token", "Content-Length": str(len(deep))}, deep)
        check(st == 400, "deeply nested JSON is a 400, not a 500")
        status, state = call(port, "token", "GET", "/api/state")
        check(status == 200 and "root" not in state, "/api/state does not disclose the server's storage path")
        before = set(glob.glob(os.path.join(tempfile.gettempdir(), "hosted-export-*")))
        for _ in range(3):
            call(port, "token", "GET", "/api/export")
        after = set(glob.glob(os.path.join(tempfile.gettempdir(), "hosted-export-*")))
        check(after <= before, "export leaves no temporary directory behind")
        status, ev = call(port, "token", "POST", "/api/evidence", {"filename": "a.lines", "content_b64": base64.b64encode(trial).decode("ascii"),
                                                                     "confirm": CONFIRM, "transport": "replay", "evidence_class": "fixture"})
        server.EXPORT_MAX, saved = 10, server.EXPORT_MAX
        status, body = call(port, "token", "GET", "/api/export")
        server.EXPORT_MAX = saved
        check(status == 413, "an export over the size limit is refused")
        # a worker that dies mid-job: the job is failed with a reason, and the queue slot comes back
        status, job = call(port, "token", "POST", "/api/jobs", {"evidence_id": ev["id"], "confirm": CONFIRM})
        owned = httpd.lab.store.claim()
        check(isinstance(owned, tuple) and len(owned) == 2, "claim returns the job id and the attempt that owns it")
        jid, _attempt = owned
        httpd.lab.store.db.execute(
            "UPDATE jobs SET started='2000-01-01T00:00:00Z', lease_until='2000-01-01T00:00:00Z', recover_count=2 WHERE id=?",
            (jid,),
        )
        httpd.lab.store.db.commit()
        n = httpd.lab.store.recover_abandoned()
        status, dead = call(port, "token", "GET", "/api/jobs/" + jid)
        check(n == 1 and dead["status"] == "failed" and "not a successful analysis" in (dead.get("error") or ""),
              "a stale running job is failed with its reason")
        status, slot = call(port, "token", "POST", "/api/jobs", {"evidence_id": ev["id"], "confirm": CONFIRM})
        check(status == 202 and slot.get("status") == "queued", "a failed stale job does not hold the queue slot")
        # an unexpected exception in a job fails that job and does not kill the worker
        status, job2 = call(port, "token", "POST", "/api/jobs", {"evidence_id": ev["id"], "confirm": CONFIRM})
        os.rename(os.path.join(rev, "blobs", ev["sha256"]), os.path.join(rev, "blobs", "moved"))
        ran = J.drain(httpd.lab.store, 30)
        status, broke = call(port, "token", "GET", "/api/jobs/" + job2["id"])
        check(ran >= 1 and broke["status"] == "failed" and "missing" in (broke.get("error") or "").lower(),
              "a missing blob fails the job instead of the worker")
        os.rename(os.path.join(rev, "blobs", "moved"), os.path.join(rev, "blobs", ev["sha256"]))
        check(not glob.glob(os.path.join(rev, "blobs", "*.tmp")), "no temporary blob files are left behind")
        status, job3 = call(port, "token", "POST", "/api/jobs", {"evidence_id": ev["id"], "confirm": CONFIRM})
        ran_next = J.drain(httpd.lab.store, 60)
        status, nxt = call(port, "token", "GET", "/api/jobs/" + job3["id"])
        check(ran_next >= 1 and nxt["status"] == "succeeded" and (nxt.get("result") or {}).get("ok") is True,
              "the worker runs a later job after an earlier job failed")
    finally:
        httpd.lab.close()
        httpd.shutdown()
        shutil.rmtree(rev, ignore_errors=True)
    # UX integration: the page's design-system assets must load in the hosted lab too (they 404'd after the merge)
    ux = tempfile.mkdtemp(prefix="hosted-ux-"); httpd = server.serve(ux, "token", port=0, with_worker=False)
    try:
        page = urllib.request.urlopen("http://127.0.0.1:%d/" % httpd.server_address[1], timeout=10).read().decode()
        import re as _re
        assets = _re.findall(r'(?:href|src)="(/ux/[^"]+)"', page)
        got = []
        for a_ in assets:
            try:
                got.append(urllib.request.urlopen("http://127.0.0.1:%d%s" % (httpd.server_address[1], a_), timeout=10).status)
            except urllib.error.HTTPError as exc:
                got.append(exc.code)
        check(len(assets) >= 5 and all(s == 200 for s in got), "every /ux/ asset the hosted page references is served (%s)" % dict(zip(assets, got)))
        for bad in ("/ux/../hosted/server.py", "/ux/guide.html", "/ux/x.py", "/ux/%2e%2e/server.py"):
            try:
                code = urllib.request.urlopen("http://127.0.0.1:%d%s" % (httpd.server_address[1], bad), timeout=10).status
            except urllib.error.HTTPError as exc:
                code = exc.code
            check(code == 404, "the /ux/ route serves only whitelisted assets (%s -> %s)" % (bad, code))
    finally:
        httpd.lab.close(); httpd.shutdown(); shutil.rmtree(ux, ignore_errors=True)
    ui = open(os.path.join(REPO, "hopdiag-ng", "app", "ui.html"), encoding="utf-8").read()
    check("baud===1200" in ui and "reset-to-bootloader" in ui, "Web Serial refuses 1200 baud (Maple reset-to-bootloader signal)")

    script = subprocess.run(["sh", os.path.join(HOSTED, "deploy.sh")], capture_output=True, text=True, check=False)
    if shutil.which("docker") and os.path.isfile(os.path.join(HOSTED, ".env")):
        check(script.returncode != 0 and "Nothing was started" in script.stdout,
              "deploy.sh refuses to start containers without --up")
    else:
        check(script.returncode != 0 and "Nothing was built" in script.stdout and "nothing was started" in script.stdout,
              "deploy.sh fails closed when Docker is absent or unconfigured")

    print("HOSTED API " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
