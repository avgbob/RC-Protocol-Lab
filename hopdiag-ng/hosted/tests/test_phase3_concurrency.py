#!/usr/bin/env python3
"""Cross-process store races.

On a9ab048, before these edits, independent processes admitted 6 jobs into a
queue of 1 and wrote 27 bytes into a 10-byte quota. A cancel that lost the
race rewrote a succeeded job to stage cancel-requested. Recovery held a write
transaction across its decision and then cleared a lease it had not rechecked.

These tests use separate processes. They do not share the in-process lock.
"""

import hashlib
import os
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HOSTED)

from store import Store, StoreError  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def _child():
    kind = sys.argv[2]
    if kind == "enqueue":
        root, eid, ready, start = sys.argv[3:7]
        store = Store(root, queue_limit=1)
        open(ready, "w").close()
        while not os.path.exists(start):
            time.sleep(0.002)
        try:
            store.enqueue(eid)
            print("OK")
        except StoreError as exc:
            print("ERR", exc.status)
        return
    if kind == "admit":
        root, n, ready, start = sys.argv[3:7]
        body = ("B%s----XX" % n).encode()
        digest = hashlib.sha256(body).hexdigest()
        store = Store(root, max_store_bytes=10)
        open(ready, "w").close()
        while not os.path.exists(start):
            time.sleep(0.002)
        try:
            store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
            print("OK")
        except StoreError as exc:
            print("ERR", exc.status)
        return
    if kind == "same":
        root, ready, start = sys.argv[3:6]
        body = b"same-bytes"
        digest = hashlib.sha256(body).hexdigest()
        store = Store(root, max_store_bytes=1000)
        open(ready, "w").close()
        while not os.path.exists(start):
            time.sleep(0.002)
        store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
        print("OK", digest)
        return
    if kind == "finish":
        root, jid, attempt = sys.argv[3:6]
        store = Store(root, lease_s=30)
        print("FINISH", store.finish(jid, {"ok": True, "report": "done"}, attempt))
        return
    if kind == "cancel":
        root, jid = sys.argv[3:5]
        store = Store(root, lease_s=30)
        job = store.request_cancel(jid)
        print("CANCEL", job["status"], job["stage"], int(job["cancel_requested"] or 0))
        return
    if kind == "heartbeat":
        root, jid, attempt = sys.argv[3:6]
        store = Store(root, lease_s=60)
        print("HEART", store.heartbeat(jid, attempt))
        return
    if kind == "recover":
        root = sys.argv[3]
        store = Store(root, lease_s=30)
        print("RECOVER", store.recover_abandoned())
        return
    raise SystemExit("unknown child " + kind)


def _spawn(args, env):
    return subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "child", *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
    )


def _release(procs, ready_dir, n):
    start = os.path.join(ready_dir, "start")
    deadline = time.time() + 8
    while time.time() < deadline and not all(os.path.exists(os.path.join(ready_dir, "r%d" % i)) for i in range(n)):
        time.sleep(0.01)
    open(start, "w").close()
    outs = []
    for proc in procs:
        out, err = proc.communicate(timeout=15)
        outs.append((out.strip(), err.strip(), proc.returncode))
    return outs


def _env(extra=None):
    env = os.environ.copy()
    env["HOSTED"] = HOSTED
    env.pop("HOSTED_TEST_BARRIER", None)
    if extra:
        env.update(extra)
    return env


def test_queue():
    root = tempfile.mkdtemp(prefix="p3-queue-")
    store = Store(root, queue_limit=1)
    body = b"queue-race"
    digest = hashlib.sha256(body).hexdigest()
    evidence = store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
    store.close()
    over = 0
    for _ in range(8):
        ready_dir = tempfile.mkdtemp()
        procs = [
            _spawn(["enqueue", root, evidence["id"], os.path.join(ready_dir, "r%d" % i), os.path.join(ready_dir, "start")], _env())
            for i in range(6)
        ]
        outs = _release(procs, ready_dir, 6)
        oks = sum(1 for out, _err, code in outs if out == "OK" and code == 0)
        if oks > 1:
            over += 1
        store = Store(root, queue_limit=1)
        store.db.execute("DELETE FROM jobs")
        store.db.commit()
        store.close()
    check(over == 0, "a queue limit of 1 admits one job across processes (%d rounds exceeded it)" % over)


def test_quota():
    root = tempfile.mkdtemp(prefix="p3-quota-")
    Store(root, max_store_bytes=10).close()
    over = 0
    for round_i in range(6):
        ready_dir = tempfile.mkdtemp()
        procs = [
            _spawn(["admit", root, "%d-%d" % (round_i, i), os.path.join(ready_dir, "r%d" % i), os.path.join(ready_dir, "start")], _env())
            for i in range(4)
        ]
        outs = _release(procs, ready_dir, 4)
        oks = sum(1 for out, _err, code in outs if out == "OK" and code == 0)
        used = 0
        for name in os.listdir(os.path.join(root, "blobs")):
            path = os.path.join(root, "blobs", name)
            if os.path.isfile(path) and not name.endswith(".tmp"):
                used += os.path.getsize(path)
        if oks > 1 or used > 10:
            over += 1
        store = Store(root, max_store_bytes=10)
        store.db.execute("DELETE FROM evidence")
        store.db.execute("DELETE FROM sessions")
        store.db.commit()
        store.close()
        for name in os.listdir(os.path.join(root, "blobs")):
            os.remove(os.path.join(root, "blobs", name))
    check(over == 0, "a 10-byte quota holds across processes (%d rounds exceeded it)" % over)


def test_dedup():
    root = tempfile.mkdtemp(prefix="p3-dedup-")
    Store(root).close()
    ready_dir = tempfile.mkdtemp()
    procs = [
        _spawn(["same", root, os.path.join(ready_dir, "r%d" % i), os.path.join(ready_dir, "start")], _env())
        for i in range(4)
    ]
    outs = _release(procs, ready_dir, 4)
    store = Store(root)
    rows = store.db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
    blobs = [name for name in os.listdir(store.blob_dir) if not name.endswith(".tmp")]
    quota = store.db.execute("SELECT used_bytes FROM store_quota WHERE id=1").fetchone()[0]
    store.close()
    check(all(out == "OK " + hashlib.sha256(b"same-bytes").hexdigest() for out, _e, code in outs if True) and rows == 4 and len(blobs) == 1 and quota == len(b"same-bytes"),
          "identical bytes are one blob and four provenance rows, counted once")


def test_orphan():
    root = tempfile.mkdtemp(prefix="p3-orphan-")
    store = Store(root, max_store_bytes=8)
    store.close()
    orphan = hashlib.sha256(b"orphan!!").hexdigest()
    with open(os.path.join(root, "blobs", orphan), "wb") as handle:
        handle.write(b"orphan!!")
    with open(os.path.join(root, "blobs", "partial.uuid.tmp"), "wb") as handle:
        handle.write(b"partial")
    store = Store(root, max_store_bytes=8)
    names = set(os.listdir(store.blob_dir))
    body = b"ok-byte"
    digest = hashlib.sha256(body).hexdigest()
    try:
        store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
        admitted = True
    except StoreError:
        admitted = False
    store.close()
    check(orphan not in names and "partial.uuid.tmp" not in names and admitted,
          "an orphan blob and a partial temp file do not consume the quota")


def _wait_ready(path):
    deadline = time.time() + 8
    while time.time() < deadline and not os.path.exists(path):
        time.sleep(0.01)
    return os.path.exists(path)


def test_cancel_versus_finish():
    root = tempfile.mkdtemp(prefix="p3-cancel-")
    barrier = tempfile.mkdtemp(prefix="p3-bar-")
    store = Store(root, lease_s=30)
    body = b"cancel-race"
    digest = hashlib.sha256(body).hexdigest()
    evidence = store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
    store.enqueue(evidence["id"])
    job_id, attempt = store.claim()
    store.close()
    env = _env({"HOSTED_TEST_BARRIER": barrier})
    finish = _spawn(["finish", root, job_id, attempt], env)
    cancel = None
    try:
        ready = _wait_ready(os.path.join(barrier, "finish.ready"))
        cancel = _spawn(["cancel", root, job_id], env)
        ready = ready and _wait_ready(os.path.join(barrier, "cancel.ready"))
        open(os.path.join(barrier, "finish.go"), "w").close()
        fout, ferr = finish.communicate(timeout=10)
        open(os.path.join(barrier, "cancel.go"), "w").close()
        cout, cerr = cancel.communicate(timeout=10)
    finally:
        if cancel and cancel.poll() is None:
            cancel.kill()
        if finish.poll() is None:
            finish.kill()
    store = Store(root)
    job = store.get_job(job_id)
    store.close()
    check(ready and job["status"] == "succeeded" and job["stage"] == "succeeded" and not job["cancel_requested"]
          and (job.get("result") or {}).get("ok") is True and "FINISH True" in fout,
          "a late cancel does not rewrite a succeeded job (%s / %s / %s)" % (job["status"], job["stage"], cout.strip() or cerr.strip()))


def test_recover_respects_heartbeat():
    root = tempfile.mkdtemp(prefix="p3-recover-")
    barrier = tempfile.mkdtemp(prefix="p3-bar-")
    store = Store(root, lease_s=30)
    body = b"lease-race"
    digest = hashlib.sha256(body).hexdigest()
    evidence = store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
    store.enqueue(evidence["id"])
    job_id, attempt = store.claim()
    store.db.execute("UPDATE jobs SET lease_until='2000-01-01T00:00:00Z' WHERE id=?", (job_id,))
    store.db.commit()
    store.close()
    env = _env({"HOSTED_TEST_BARRIER": barrier})
    recover = _spawn(["recover", root], env)
    heart = None
    try:
        ready = _wait_ready(os.path.join(barrier, "recover.ready"))
        heart = _spawn(["heartbeat", root, job_id, attempt], env)
        hout, herr = heart.communicate(timeout=10)
        open(os.path.join(barrier, "recover.go"), "w").close()
        rout, rerr = recover.communicate(timeout=10)
    finally:
        if heart and heart.poll() is None:
            heart.kill()
        if recover.poll() is None:
            recover.kill()
    store = Store(root)
    job = store.get_job(job_id)
    store.close()
    check(ready and "HEART True" in hout and job["status"] == "running" and job["attempt_id"] == attempt
          and job["lease_until"] and job["lease_until"] > "2000-01-01T00:00:00Z",
          "recovery does not clear a lease a live worker just extended (%s %s)" % (job["status"], rout.strip() or rerr.strip() or herr.strip()))


def test_stale_attempt_process():
    root = tempfile.mkdtemp(prefix="p3-stale-")
    store = Store(root, lease_s=30)
    body = b"stale"
    digest = hashlib.sha256(body).hexdigest()
    evidence = store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
    store.enqueue(evidence["id"])
    job_id, attempt_a = store.claim()
    store.db.execute("UPDATE jobs SET lease_until='2000-01-01T00:00:00Z' WHERE id=?", (job_id,))
    store.db.commit()
    store.recover_abandoned()
    _again, attempt_b = store.claim()
    store.close()
    proc = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "child", "finish", root, job_id, attempt_a],
        capture_output=True, text=True, env=_env(),
    )
    store = Store(root)
    job = store.get_job(job_id)
    store.close()
    check(proc.stdout.strip() == "FINISH False" and job["status"] == "running" and job["attempt_id"] == attempt_b,
          "a stale process cannot finish the attempt that replaced it")
    db = sqlite3.connect(os.path.join(root, "lab.sqlite"))
    db.close()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "child":
        _child()
        return 0
    for fn in (test_queue, test_quota, test_dedup, test_orphan, test_cancel_versus_finish, test_recover_respects_heartbeat, test_stale_attempt_process):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            check(False, "%s raised %s: %s" % (fn.__name__, type(exc).__name__, exc))
    print("PHASE3 CONCURRENCY " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(main())
