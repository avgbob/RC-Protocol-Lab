#!/usr/bin/env python3
"""Consistent SQLite snapshot of the hosted lab.

Uses the SQLite online backup API so a live WAL is included in lab.sqlite.
This is the implemented store. It does not talk to PostgreSQL or Supabase.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys


def fail(message):
    sys.stderr.write(message + "\n")
    raise SystemExit(2)


def verify(directory):
    db_path = os.path.join(directory, "lab.sqlite")
    if not os.path.isfile(db_path):
        fail("no lab.sqlite. Nothing was verified.")
    db = sqlite3.connect(db_path)
    try:
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            fail("integrity_check failed: %s" % integrity)
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "evidence" not in tables:
            fail("evidence table is missing. Nothing was restored.")
        rows = list(db.execute("SELECT id, sha256 FROM evidence"))
    finally:
        db.close()
    blob_dir = os.path.join(directory, "blobs")
    for _row_id, digest in rows:
        path = os.path.join(blob_dir, digest)
        if not os.path.isfile(path):
            fail("blob %s is missing. Nothing was restored." % digest)
        data = open(path, "rb").read()
        if hashlib.sha256(data).hexdigest() != digest:
            fail("blob %s does not match the recorded SHA-256. Nothing was restored." % digest)
    manifest_path = os.path.join(directory, "manifest.json")
    if os.path.isfile(manifest_path):
        manifest = json.loads(open(manifest_path, encoding="utf-8").read())
        if manifest.get("evidence") != len(rows):
            fail("manifest evidence count does not match the database. Nothing was restored.")
    return rows


def backup(root, dest):
    source = os.path.join(root, "lab.sqlite")
    if not os.path.isfile(source):
        fail("no lab.sqlite in %s. Nothing was backed up." % root)
    os.makedirs(dest, exist_ok=True)
    src = sqlite3.connect(source, timeout=10)
    dst_path = os.path.join(dest, "lab.sqlite")
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    snap = sqlite3.connect(dst_path)
    try:
        tables = {row[0] for row in snap.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "evidence" not in tables:
            fail("snapshot has no evidence table. Nothing was backed up.")
        evidence = list(snap.execute("SELECT id, sha256 FROM evidence"))
    finally:
        snap.close()
    blob_dest = os.path.join(dest, "blobs")
    os.makedirs(blob_dest, exist_ok=True)
    copied = []
    seen = set()
    for _row_id, digest in evidence:
        if digest in seen:
            continue
        seen.add(digest)
        src_blob = os.path.join(root, "blobs", digest)
        if not os.path.isfile(src_blob):
            fail("blob %s is missing. Nothing was backed up." % digest)
        data = open(src_blob, "rb").read()
        if hashlib.sha256(data).hexdigest() != digest:
            fail("blob %s does not match the recorded SHA-256. Nothing was backed up." % digest)
        with open(os.path.join(blob_dest, digest), "wb") as handle:
            handle.write(data)
        copied.append(digest)
    manifest = {
        "evidence": len(evidence),
        "blobs": sorted(copied),
        "integrity": "ok",
        "store": "sqlite",
        "note": "Online SQLite backup. The WAL is included in lab.sqlite. PostgreSQL was not used.",
    }
    with open(os.path.join(dest, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1)
        handle.write("\n")
    verify(dest)


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "backup":
        backup(sys.argv[2], sys.argv[3])
        return
    if len(sys.argv) == 3 and sys.argv[1] == "verify":
        verify(sys.argv[2])
        return
    fail("usage: snapshot.py backup ROOT DEST | snapshot.py verify DEST")


if __name__ == "__main__":
    main()
