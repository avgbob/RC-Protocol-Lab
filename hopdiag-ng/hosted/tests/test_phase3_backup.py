#!/usr/bin/env python3
"""Crash-safe publication. SIGKILL tests are not power-loss tests."""

import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HOSTED)

import snapshot  # noqa: E402
from store import Store  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def _store():
    root = tempfile.mkdtemp(prefix="p3-bak-")
    store = Store(root)
    body = b"backup-body"
    digest = hashlib.sha256(body).hexdigest()
    store.add_evidence(digest, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")
    store.close()
    return root, digest


def test_atomic_archive_and_version():
    root, digest = _store()
    stage = tempfile.mkdtemp()
    snapshot.backup(root, stage)
    manifest = json.loads(open(os.path.join(stage, "manifest.json"), encoding="utf-8").read())
    tar_path = os.path.join(tempfile.mkdtemp(), "lab.tar")
    snapshot.pack_archive(stage, tar_path)
    dest = os.path.join(tempfile.mkdtemp(), "restored")
    keep = os.path.join(os.path.dirname(dest), "unrelated.txt")
    open(keep, "w").write("keep")
    snapshot.restore_archive(tar_path, dest)
    blob = open(os.path.join(dest, "blobs", digest), "rb").read()
    check(manifest.get("manifest_version") == 1 and blob == b"backup-body" and open(keep).read() == "keep"
          and not os.path.exists(tar_path + ".partial"),
          "a packed archive restores by rename and keeps an unrelated sibling")


def test_limits():
    root, _digest = _store()
    stage = tempfile.mkdtemp()
    snapshot.backup(root, stage)
    tar_path = os.path.join(tempfile.mkdtemp(), "lab.tar")
    snapshot.pack_archive(stage, tar_path)
    dest = os.path.join(tempfile.mkdtemp(), "out")
    try:
        snapshot.restore_archive(tar_path, dest, max_members=1)
        limited = False
    except SystemExit:
        limited = True
    check(limited and not os.path.exists(dest), "too many archive members are rejected before publication")
    dest2 = os.path.join(tempfile.mkdtemp(), "out2")
    try:
        snapshot.restore_archive(tar_path, dest2, max_bytes=32)
        bounded = False
    except SystemExit:
        bounded = True
    check(bounded and not os.path.exists(dest2), "an archive over the byte cap is not published")


def test_sigkill_archive():
    root, _digest = _store()
    stage = tempfile.mkdtemp()
    snapshot.backup(root, stage)
    dest = os.path.join(tempfile.mkdtemp(), "lab.tar")
    env = os.environ.copy()
    env["HOSTED_TEST_KILL"] = "archive-partial"
    proc = subprocess.run(
        [sys.executable, os.path.join(HOSTED, "snapshot.py"), "pack", stage, dest],
        env=env, capture_output=True, text=True,
    )
    check(proc.returncode == -signal.SIGKILL and not os.path.exists(dest) and os.path.exists(dest + ".partial"),
          "SIGKILL before the archive rename does not publish the destination")


def test_sigkill_restore_recovers():
    root, digest = _store()
    stage = tempfile.mkdtemp()
    snapshot.backup(root, stage)
    tar_path = os.path.join(tempfile.mkdtemp(), "lab.tar")
    snapshot.pack_archive(stage, tar_path)
    dest = os.path.join(tempfile.mkdtemp(), "restored")
    env = os.environ.copy()
    env["HOSTED_TEST_KILL"] = "restore-partial"
    proc = subprocess.run(
        [sys.executable, os.path.join(HOSTED, "snapshot.py"), "restore", tar_path, dest],
        env=env, capture_output=True, text=True,
    )
    killed = proc.returncode == -signal.SIGKILL and not os.path.exists(dest) and os.path.isdir(dest + ".partial")
    if killed:
        snapshot.recover_partial(dest)
    blob = os.path.join(dest, "blobs", digest)
    check(killed and os.path.isfile(blob) and open(blob, "rb").read() == b"backup-body" and not os.path.exists(dest + ".partial"),
          "SIGKILL after the partial rename is recovered by promoting the verified tree")


def main():
    for fn in (test_atomic_archive_and_version, test_limits, test_sigkill_archive, test_sigkill_restore_recovers):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            check(False, "%s raised %s: %s" % (fn.__name__, type(exc).__name__, exc))
    print("PHASE3 BACKUP " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(main())
