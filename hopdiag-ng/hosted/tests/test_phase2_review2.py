#!/usr/bin/env python3
"""Regressions for the review of phase 2 at 858cc80.

These checks failed on that commit: Compose required POSTGRES_PASSWORD while
starting SQLite only, the API thread ran analysis with --no-worker, restore
extracted a tar straight into the destination, and the store cap was a
hardcoded 8 GiB that ignored HOSTED_MAX_STORE_BYTES. They pass after the
corrections. No Docker daemon, serial port, or firmware command is used.
"""

import base64
import hashlib
import io
import os
import re
import sqlite3
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
APP = os.path.abspath(os.path.join(HOSTED, "..", "app"))
REPO = os.path.abspath(os.path.join(HOSTED, "..", ".."))
sys.path.insert(0, HOSTED)
sys.path.insert(0, APP)

import hopdiag_log_analyze as HA  # noqa: E402
import jobs  # noqa: E402
import server  # noqa: E402
import snapshot  # noqa: E402
from store import Store  # noqa: E402

fails = 0
SCALAR = re.compile(r"\$\{([A-Za-z0-9_]+)(?::-([^}]*))?(?::\?[^}]*)?\}")


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def call(port, token, method, path, payload=None, timeout=30):
    data = None if payload is None else __import__("json").dumps(payload).encode("utf-8")
    headers = {}
    if token:
        headers["X-HDNG-Token"] = token
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
            body = __import__("json").loads(raw.decode("utf-8")) if raw[:1] in (b"{", b"[") else raw
            return res.status, body
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = __import__("json").loads(raw.decode("utf-8"))
        except ValueError:
            body = {"error": raw.decode("utf-8", "replace")}
        return exc.code, body


def resolve_scalar(raw, env):
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1]
    match = re.fullmatch(r"\$\{([A-Za-z0-9_]+):-([^}]*)\}", text)
    if match:
        return env.get(match.group(1), match.group(2))
    match = re.fullmatch(r"\$\{([A-Za-z0-9_]+)(?::\?[^}]*)?\}", text)
    if match:
        if env.get(match.group(1), "") == "":
            raise KeyError(match.group(1))
        return env[match.group(1)]
    return text


def service_values(text, key):
    found = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(key + ":"):
            found.append(stripped.split(":", 1)[1].strip())
    return found


def p2_007_and_cap():
    compose_path = os.path.join(HOSTED, "docker-compose.yml")
    overlay_path = os.path.join(HOSTED, "docker-compose.postgres.yml")
    compose = open(compose_path, encoding="utf-8").read()
    example = open(os.path.join(HOSTED, ".env.example"), encoding="utf-8").read()
    check("POSTGRES_PASSWORD" not in compose,
          "P2-007 the default Compose file does not interpolate POSTGRES_PASSWORD")
    check(os.path.isfile(overlay_path), "P2-007 PostgreSQL is a separate Compose file")
    overlay = open(overlay_path, encoding="utf-8").read() if os.path.isfile(overlay_path) else ""
    check('${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD}' in overlay
          and 'profiles: ["postgres"]' in overlay
          and "POSTGRES_PASSWORD:-" not in overlay
          and 'POSTGRES_PASSWORD: ""' not in overlay
          and "POSTGRES_PASSWORD: ''" not in overlay,
          "P2-007 the postgres overlay still rejects a missing or empty password")
    deploy = open(os.path.join(HOSTED, "deploy.sh"), encoding="utf-8").read()
    check("docker-compose.postgres.yml" not in deploy and "--profile postgres" not in deploy,
          "P2-007 deploy.sh does not start PostgreSQL")
    values = service_values(compose, "HOSTED_MAX_STORE_BYTES")
    same = False
    try:
        same = (len(values) == 2 and values[0] == values[1]
                and resolve_scalar(values[0], {}) == "536870912"
                and resolve_scalar(values[0], {"HOSTED_MAX_STORE_BYTES": "32"}) == "32"
                and resolve_scalar(values[1], {"HOSTED_MAX_STORE_BYTES": "64"}) == "64")
    except KeyError:
        same = False
    check(same and "8589934592" not in compose and "HOSTED_MAX_STORE_BYTES=536870912" in example,
          "HOSTED_MAX_STORE_BYTES is the same configurable value on the API and the worker")
    payload = b"0123456789abcdef"
    digest = hashlib.sha256(payload).hexdigest()

    def admit(cap):
        root = tempfile.mkdtemp(prefix="p2-cap-")
        httpd = server.serve(root, "cap-token", port=0, with_worker=False, auth_mode="token",
                             max_bytes=1000, max_store_bytes=cap, timeout_s=1)
        try:
            return call(httpd.server_address[1], "cap-token", "POST", "/api/evidence", {
                "filename": "cap.lines",
                "content_b64": base64.b64encode(payload).decode("ascii"),
                "confirm": HA.CONFIRM,
                "transport": "replay",
                "evidence_class": "replay",
            })
        finally:
            httpd.lab.close()
            httpd.shutdown()

    status_small, _small = admit(8)
    status_large, large = admit(64)
    check(status_small == 507 and status_large == 200 and large.get("sha256") == digest,
          "changing HOSTED_MAX_STORE_BYTES changes admission of the same bytes")


def p2_007_smoke_isolation():
    text = open(os.path.join(HOSTED, "compose-smoke.sh"), encoding="utf-8").read()
    check("cat > .env" not in text and "rm -f .env" not in text and "rm .env" not in text,
          "compose-smoke does not write or delete a developer .env")
    check('protocol-lab-smoke-$$' in text and '-p "$PROJECT"' in text,
          "compose-smoke uses an isolated Compose project")
    check("docker compose --env-file .env" not in text and "down -v" in text,
          "compose-smoke does not tear down the default project volumes")
    check("Nothing was built" in text and "/api/login" in text and "/api/evidence" in text
          and "cancel" in text and "backup.sh" in text and "restore.sh" in text
          and "lease_until" in text and "restart api" in text,
          "compose-smoke still covers auth, upload, cancel, recovery, restart, and backup")


def p2_008():
    calls = {"analyze": 0, "run": 0}
    real_analyze = HA.analyze_capture
    real_run = jobs.run_job

    def spy_analyze(*args, **kwargs):
        calls["analyze"] += 1
        return {"ok": True, "report": "api-thread", "exitCode": 0}

    def spy_run(*args, **kwargs):
        calls["run"] += 1
        return real_run(*args, **kwargs)

    HA.analyze_capture = spy_analyze
    jobs.run_job = spy_run
    root = tempfile.mkdtemp(prefix="p2-008-")
    httpd = server.serve(root, "wait-token", port=0, with_worker=False, auth_mode="token", timeout_s=1)
    try:
        started = time.monotonic()
        status, body = call(httpd.server_address[1], "wait-token", "POST", "/api/hopdiag-log/analyze", {
            "filename": "cap.lines",
            "content_b64": base64.b64encode(b"not-a-real-capture\n").decode("ascii"),
            "confirm": HA.CONFIRM,
        })
        elapsed = time.monotonic() - started
        db = sqlite3.connect(os.path.join(root, "lab.sqlite"))
        try:
            job = db.execute("SELECT status, result_json FROM jobs").fetchone()
            evidence = db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
        finally:
            db.close()
        check(status == 504 and body.get("ok") is False and "did not finish" in body.get("error", "")
              and calls["analyze"] == 0 and calls["run"] == 0
              and job is not None and job[0] == "queued" and job[1] is None and evidence == 1
              and elapsed < 8 and not os.path.isdir(os.path.join(root, "hopdiag-log-originals")),
              "P2-008 a stopped worker does not run analysis and the request stays bounded")
    finally:
        HA.analyze_capture = real_analyze
        jobs.run_job = real_run
        httpd.lab.close()
        httpd.shutdown()

    seen = []
    real_analyze = HA.analyze_capture

    def wrapped(*args, **kwargs):
        seen.append(threading.current_thread().name)
        return real_analyze(*args, **kwargs)

    HA.analyze_capture = wrapped
    root = tempfile.mkdtemp(prefix="p2-008-worker-")
    trial = open(os.path.join(REPO, "hopdiag-ng", "host", "tests", "data", "hopdiag_one_trial.lines"), "rb").read()
    httpd = server.serve(root, "wait-token", port=0, with_worker=True, auth_mode="token", timeout_s=90)
    try:
        status, body = call(httpd.server_address[1], "wait-token", "POST", "/api/hopdiag-log/analyze", {
            "filename": "hopdiag_one_trial.lines",
            "content_b64": base64.b64encode(trial).decode("ascii"),
            "confirm": HA.CONFIRM,
        }, timeout=90)
        check(status == 200 and body.get("ok") is True and seen == ["hosted-worker"],
              "P2-008 the compatibility route waits for the worker thread and does not analyze itself")
    finally:
        HA.analyze_capture = real_analyze
        httpd.lab.close()
        httpd.shutdown()

    source = open(os.path.join(HOSTED, "server.py"), encoding="utf-8").read()
    start = source.index("def _wait_for_job")
    end = source.index("\ndef main", start)
    body = source[start:end]
    check("run_job" not in body and "claim_job" not in body and "analyze_capture" not in body,
          "P2-008 _wait_for_job only polls")


def _tar(path, members):
    with tarfile.open(path, "w") as tar:
        for info, data in members:
            if data is None:
                tar.addfile(info)
            else:
                payload = data if isinstance(data, bytes) else data.encode("utf-8")
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))


def _regular(name, data):
    info = tarfile.TarInfo(name)
    info.type = tarfile.REGTYPE
    info.mode = 0o644
    return info, data


def _run_restore(archive, dest):
    import subprocess
    return subprocess.run(
        ["sh", os.path.join(HOSTED, "restore.sh"), archive, dest],
        capture_output=True, text=True,
    )


def _good_archive():
    root = tempfile.mkdtemp(prefix="p2-009-src-")
    store = Store(root)
    body = b"restore-bytes"
    digest = hashlib.sha256(body).hexdigest()
    store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {"keep": True}, "ada", "ada")
    store.close()
    stage = tempfile.mkdtemp(prefix="p2-009-stage-")
    snapshot.backup(root, stage)
    archive = os.path.join(tempfile.mkdtemp(prefix="p2-009-tar-"), "ok.tar")
    import subprocess
    subprocess.check_call(["tar", "-C", stage, "-cf", archive, "lab.sqlite", "blobs", "manifest.json"])
    return archive, digest, body


def p2_009():
    archive, digest, body = _good_archive()
    parent = tempfile.mkdtemp(prefix="p2-009-ok-")
    dest = os.path.join(parent, "out")
    os.makedirs(dest)
    open(os.path.join(dest, "keep.txt"), "w", encoding="utf-8").write("keep")
    restored = _run_restore(archive, dest)
    blob = os.path.join(dest, "blobs", digest)
    table = []
    try:
        db = sqlite3.connect(os.path.join(dest, "lab.sqlite"))
        table = list(db.execute("SELECT sha256 FROM evidence"))
        db.close()
    except sqlite3.Error:
        table = []
    check(restored.returncode == 0 and table == [(digest,)]
          and open(blob, "rb").read() == body and open(os.path.join(dest, "keep.txt"), encoding="utf-8").read() == "keep",
          "P2-009 a normal restore publishes the snapshot and leaves unrelated files")

    sibling = os.path.join(parent, "sibling.txt")
    open(sibling, "w", encoding="utf-8").write("safe")
    slip = os.path.join(parent, "slip.tar")
    _tar(slip, [_regular("../sibling.txt", b"PWNED"), _regular("lab.sqlite", b"nope")])
    slip_dest = os.path.join(parent, "slip-dest")
    os.makedirs(slip_dest)
    slipped = _run_restore(slip, slip_dest)
    check(slipped.returncode != 0 and open(sibling, encoding="utf-8").read() == "safe"
          and "Nothing was restored" in slipped.stderr
          and not os.path.exists(os.path.join(slip_dest, "lab.sqlite")),
          "P2-009 a traversal member does not write outside the destination")

    outside = os.path.join(parent, "absolute.txt")
    absolute = os.path.join(parent, "abs.tar")
    _tar(absolute, [_regular(outside, b"PWNED")])
    abs_dest = os.path.join(parent, "abs-dest")
    os.makedirs(abs_dest)
    abs_run = _run_restore(absolute, abs_dest)
    check(abs_run.returncode != 0 and not os.path.exists(outside)
          and os.listdir(abs_dest) == [],
          "P2-009 an absolute member is rejected and writes nothing")

    secret = os.path.join(parent, "secret.txt")
    open(secret, "w", encoding="utf-8").write("SECRET-BYTES")
    secret_hash = hashlib.sha256(b"SECRET-BYTES").hexdigest()
    link_db = tempfile.mkdtemp(prefix="p2-009-linkdb-")
    link_store = Store(link_db)
    link_store.add_evidence(secret_hash, "a.lines", b"SECRET-BYTES", "replay", "contributor", {}, {}, "ada", "ada")
    link_store.close()
    link_stage = tempfile.mkdtemp(prefix="p2-009-linkstage-")
    snapshot.backup(link_db, link_stage)
    link_archive = os.path.join(parent, "link.tar")
    with tarfile.open(link_archive, "w") as tar:
        tar.add(os.path.join(link_stage, "lab.sqlite"), arcname="lab.sqlite")
        tar.add(os.path.join(link_stage, "manifest.json"), arcname="manifest.json")
        info = tarfile.TarInfo("blobs/" + secret_hash)
        info.type = tarfile.SYMTYPE
        info.linkname = secret
        tar.addfile(info)
    link_dest = os.path.join(parent, "link-dest")
    os.makedirs(link_dest)
    linked = _run_restore(link_archive, link_dest)
    blob_path = os.path.join(link_dest, "blobs", secret_hash)
    check(linked.returncode != 0 and not os.path.islink(blob_path)
          and open(secret, encoding="utf-8").read() == "SECRET-BYTES",
          "P2-009 a symlink blob is not extracted or followed")

    hard = os.path.join(parent, "hard.tar")
    info = tarfile.TarInfo("lab.sqlite")
    info.type = tarfile.LNKTYPE
    info.linkname = secret
    _tar(hard, [(info, None)])
    hard_dest = os.path.join(parent, "hard-dest")
    os.makedirs(hard_dest)
    hard_run = _run_restore(hard, hard_dest)
    check(hard_run.returncode != 0 and not os.path.exists(os.path.join(hard_dest, "lab.sqlite")),
          "P2-009 a hardlink member is rejected")

    device = os.path.join(parent, "dev.tar")
    info = tarfile.TarInfo("lab.sqlite")
    info.type = tarfile.CHRTYPE
    info.devmajor = 1
    info.devminor = 3
    _tar(device, [(info, None)])
    dev_dest = os.path.join(parent, "dev-dest")
    os.makedirs(dev_dest)
    dev_run = _run_restore(device, dev_dest)
    check(dev_run.returncode != 0 and not os.path.exists(os.path.join(dev_dest, "lab.sqlite")),
          "P2-009 a device member is rejected")

    odd = os.path.join(parent, "odd.tar")
    _tar(odd, [_regular("evil.txt", b"no"), _regular("blobs/not-a-hash", b"no")])
    odd_dest = os.path.join(parent, "odd-dest")
    os.makedirs(odd_dest)
    odd_run = _run_restore(odd, odd_dest)
    check(odd_run.returncode != 0 and not os.path.exists(os.path.join(odd_dest, "evil.txt"))
          and not os.path.exists(os.path.join(odd_dest, "blobs")),
          "P2-009 unexpected member names are rejected")

    corrupt = os.path.join(parent, "corrupt.tar")
    with tarfile.open(archive, "r") as src, tarfile.open(corrupt, "w") as dst:
        for member in src.getmembers():
            data = src.extractfile(member).read() if member.isfile() else None
            if member.name.startswith("blobs/") and data:
                flipped = bytearray(data)
                flipped[0] ^= 0xFF
                data = bytes(flipped)
            info = tarfile.TarInfo(member.name)
            if member.isdir():
                info.type = tarfile.DIRTYPE
                dst.addfile(info)
            else:
                info.size = len(data)
                dst.addfile(info, io.BytesIO(data))
    corrupt_dest = os.path.join(parent, "corrupt-dest")
    os.makedirs(corrupt_dest)
    open(os.path.join(corrupt_dest, "keep.txt"), "w", encoding="utf-8").write("keep")
    corrupt_run = _run_restore(corrupt, corrupt_dest)
    check(corrupt_run.returncode != 0 and not os.path.exists(os.path.join(corrupt_dest, "lab.sqlite"))
          and open(os.path.join(corrupt_dest, "keep.txt"), encoding="utf-8").read() == "keep",
          "P2-009 a corrupted blob is not published")

    existing = os.path.join(parent, "existing")
    os.makedirs(os.path.join(existing, "blobs"))
    open(os.path.join(existing, "lab.sqlite"), "wb").write(b"original-db")
    open(os.path.join(existing, "manifest.json"), "w", encoding="utf-8").write("original-manifest")
    open(os.path.join(existing, "blobs", "unrelated.txt"), "w", encoding="utf-8").write("unrelated")
    open(os.path.join(existing, "keep.txt"), "w", encoding="utf-8").write("keep")
    existing_run = _run_restore(archive, existing)
    check(existing_run.returncode != 0
          and open(os.path.join(existing, "lab.sqlite"), "rb").read() == b"original-db"
          and open(os.path.join(existing, "manifest.json"), encoding="utf-8").read() == "original-manifest"
          and open(os.path.join(existing, "blobs", "unrelated.txt"), encoding="utf-8").read() == "unrelated"
          and open(os.path.join(existing, "keep.txt"), encoding="utf-8").read() == "keep",
          "P2-009 an existing store is not modified")

    manifest_only = os.path.join(parent, "manifest-only")
    os.makedirs(manifest_only)
    manifest_path = os.path.join(manifest_only, "manifest.json")
    open(manifest_path, "w", encoding="utf-8").write("original-manifest")
    manifest_run = _run_restore(corrupt, manifest_only)
    manifest_text = open(manifest_path, encoding="utf-8").read() if os.path.isfile(manifest_path) else ""
    check(manifest_run.returncode != 0 and manifest_text == "original-manifest"
          and not os.path.exists(os.path.join(manifest_only, "lab.sqlite")),
          "P2-009 a failed restore does not delete a pre-existing manifest")

    if not hasattr(snapshot, "restore_archive"):
        check(False, "P2-009 restore stages and can be interrupted before publication")
        check(False, "P2-009 an interruption during publication rolls back only restored files")
    else:
        interrupt_dest = os.path.join(parent, "interrupt")
        os.makedirs(interrupt_dest)
        open(os.path.join(interrupt_dest, "keep.txt"), "w", encoding="utf-8").write("keep")
        try:
            snapshot.restore_archive(archive, interrupt_dest, interrupt_before="publish")
            interrupted = None
        except SystemExit as exc:
            interrupted = exc
        check(interrupted is not None and interrupted.code == 2
              and not os.path.exists(os.path.join(interrupt_dest, "lab.sqlite"))
              and not os.path.exists(os.path.join(interrupt_dest, "blobs"))
              and open(os.path.join(interrupt_dest, "keep.txt"), encoding="utf-8").read() == "keep",
              "P2-009 restore stages and can be interrupted before publication")
        mid = os.path.join(parent, "mid")
        os.makedirs(mid)
        open(os.path.join(mid, "keep.txt"), "w", encoding="utf-8").write("keep")
        try:
            snapshot.restore_archive(archive, mid, interrupt_before="manifest.json")
            mid_exit = None
        except SystemExit as exc:
            mid_exit = exc
        check(mid_exit is not None and mid_exit.code == 2
              and not os.path.exists(os.path.join(mid, "lab.sqlite"))
              and not os.path.exists(os.path.join(mid, "manifest.json"))
              and not os.path.exists(os.path.join(mid, "blobs"))
              and open(os.path.join(mid, "keep.txt"), encoding="utf-8").read() == "keep",
              "P2-009 an interruption during publication rolls back only restored files")

    live = tempfile.mkdtemp(prefix="p2-009-live-")
    live_store = Store(live)
    owned = b"owned-bytes"
    owned_hash = hashlib.sha256(owned).hexdigest()
    live_store.add_evidence(owned_hash, "a.lines", owned, "replay", "contributor", {}, {}, "ada", "ada")
    live_store.close()
    real_db = os.path.join(live, "lab.sqlite")
    moved = real_db + ".real"
    os.rename(real_db, moved)
    os.symlink(moved, real_db)
    try:
        snapshot.backup(live, tempfile.mkdtemp(prefix="p2-009-symdb-"))
        db_link = None
    except SystemExit as exc:
        db_link = exc
    check(db_link is not None and db_link.code == 2, "P2-009 backup refuses a symlink lab.sqlite")
    os.remove(real_db)
    os.rename(moved, real_db)
    blob = os.path.join(live, "blobs", owned_hash)
    other = os.path.join(live, "same-bytes")
    open(other, "wb").write(owned)
    os.remove(blob)
    os.symlink(other, blob)
    try:
        snapshot.backup(live, tempfile.mkdtemp(prefix="p2-009-symblob-"))
        blob_link = None
    except SystemExit as exc:
        blob_link = exc
    check(blob_link is not None and blob_link.code == 2, "P2-009 backup refuses a symlink blob")

    race_root = tempfile.mkdtemp(prefix="p2-009-race-")
    race = Store(race_root)
    stop = threading.Event()

    def writer():
        n = 0
        while not stop.is_set():
            payload = ("race-%d-%s" % (n, time.time())).encode("ascii")
            digest = hashlib.sha256(payload).hexdigest()
            race.add_evidence(digest, "r.lines", payload, "replay", "contributor", {}, {}, "ada", "ada")
            n += 1

    thread = threading.Thread(target=writer, name="race-writer")
    thread.start()
    time.sleep(0.05)
    outcomes = []
    for _ in range(8):
        folder = tempfile.mkdtemp(prefix="p2-009-raceout-")
        try:
            snapshot.backup(race_root, folder)
        except SystemExit:
            outcomes.append("closed")
            continue
        try:
            db = sqlite3.connect(os.path.join(folder, "lab.sqlite"))
            rows = list(db.execute("SELECT sha256 FROM evidence"))
            db.close()
            for (item_hash,) in rows:
                item_path = os.path.join(folder, "blobs", item_hash)
                if os.path.islink(item_path) or hashlib.sha256(open(item_path, "rb").read()).hexdigest() != item_hash:
                    raise RuntimeError("inconsistent blob")
            outcomes.append("verified")
        except Exception:
            outcomes.append("bad")
    stop.set()
    thread.join(timeout=5)
    final = tempfile.mkdtemp(prefix="p2-009-final-")
    final_ok = True
    try:
        snapshot.backup(race_root, final)
        db = sqlite3.connect(os.path.join(final, "lab.sqlite"))
        rows = list(db.execute("SELECT sha256 FROM evidence"))
        db.close()
        for (item_hash,) in rows:
            item_path = os.path.join(final, "blobs", item_hash)
            if hashlib.sha256(open(item_path, "rb").read()).hexdigest() != item_hash:
                final_ok = False
    except SystemExit:
        final_ok = False
    race.close()
    check(outcomes and "bad" not in outcomes and final_ok and "verified" in outcomes,
          "P2-009 a concurrent submission is either in a verified snapshot or the backup fails closed")


def main():
    for fn in (p2_007_and_cap, p2_007_smoke_isolation, p2_008, p2_009):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            check(False, "%s raised %s: %s" % (fn.__name__, type(exc).__name__, exc))
    print("PHASE2 REVIEW2 " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
