#!/usr/bin/env python3
"""Consistent SQLite snapshot of the hosted lab.

Uses the SQLite online backup API so a live WAL is included in lab.sqlite.
Restore extracts an allowlist of regular files into a staging directory and
publishes them only after verification. This is the implemented store. It
does not talk to PostgreSQL or Supabase.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import tarfile
import tempfile

BLOB_NAME = re.compile(r"[0-9a-f]{64}\Z")
REQUIRED = ("lab.sqlite", "manifest.json")


def fail(message):
    sys.stderr.write(message + "\n")
    raise SystemExit(2)


def _regular_file(path):
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode)


def _read_regular(path, label):
    if os.path.islink(path) or not _regular_file(path):
        fail("%s is not a regular file. Nothing was copied." % label)
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        fail("%s could not be read (%s). Nothing was copied." % (label, exc))
    try:
        chunks = []
        while True:
            block = os.read(fd, 1024 * 1024)
            if not block:
                break
            chunks.append(block)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _write_bytes(path, data):
    temporary = path + ".partial"
    try:
        with open(temporary, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise


def verify(directory):
    db_path = os.path.join(directory, "lab.sqlite")
    if not _regular_file(db_path):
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
    if os.path.lexists(blob_dir) and (os.path.islink(blob_dir) or not os.path.isdir(blob_dir)):
        fail("blobs is not a directory. Nothing was restored.")
    for _row_id, digest in rows:
        path = os.path.join(blob_dir, digest)
        if not _regular_file(path):
            fail("blob %s is missing. Nothing was restored." % digest)
        data = _read_regular(path, "blob %s" % digest)
        if hashlib.sha256(data).hexdigest() != digest:
            fail("blob %s does not match the recorded SHA-256. Nothing was restored." % digest)
    manifest_path = os.path.join(directory, "manifest.json")
    if os.path.islink(manifest_path):
        fail("manifest.json is a symlink. Nothing was restored.")
    if os.path.isfile(manifest_path):
        manifest = json.loads(_read_regular(manifest_path, "manifest.json").decode("utf-8"))
        if manifest.get("evidence") != len(rows):
            fail("manifest evidence count does not match the database. Nothing was restored.")
    return rows


def backup(root, dest):
    source = os.path.join(root, "lab.sqlite")
    if os.path.islink(source) or not _regular_file(source):
        fail("lab.sqlite is not a regular file. Nothing was backed up.")
    blob_root = os.path.join(root, "blobs")
    if os.path.islink(blob_root):
        fail("blobs is a symlink. Nothing was backed up.")
    os.makedirs(dest, exist_ok=True)
    src = sqlite3.connect(source, timeout=30)
    dst_path = os.path.join(dest, "lab.sqlite")
    dst = sqlite3.connect(dst_path)
    try:
        try:
            src.backup(dst)
        except sqlite3.OperationalError as exc:
            fail("the database was locked (%s). Nothing was backed up." % exc)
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
        src_blob = os.path.join(blob_root, digest)
        if os.path.islink(src_blob) or not _regular_file(src_blob):
            fail("blob %s is not a regular file. Nothing was backed up." % digest)
        data = _read_regular(src_blob, "blob %s" % digest)
        if hashlib.sha256(data).hexdigest() != digest:
            fail("blob %s does not match the recorded SHA-256. Nothing was backed up." % digest)
        _write_bytes(os.path.join(blob_dest, digest), data)
        copied.append(digest)
    manifest = {
        "evidence": len(evidence),
        "blobs": sorted(copied),
        "integrity": "ok",
        "store": "sqlite",
        "note": (
            "Online SQLite backup of committed rows. Blobs are copied afterward by hash. "
            "A missing blob, a symlink, or a hash mismatch fails the backup. "
            "A commit after the snapshot is absent. In-flight *.tmp files are not included. "
            "This is not a single filesystem freeze. PostgreSQL was not used."
        ),
    }
    _write_bytes(os.path.join(dest, "manifest.json"), (json.dumps(manifest, indent=1) + "\n").encode("utf-8"))
    verify(dest)


def _normalize(name):
    if not isinstance(name, str) or not name or "\x00" in name:
        fail("archive member name is empty. Nothing was restored.")
    norm = name.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        fail("archive member %s is absolute. Nothing was restored." % name)
    while norm.startswith("./"):
        norm = norm[2:]
    parts = [part for part in norm.split("/") if part != ""]
    if not parts or any(part in (".", "..") for part in parts):
        fail("archive member %s escapes the archive. Nothing was restored." % name)
    return "/".join(parts)


def _classify(member, rel):
    if (member.issym() or member.islnk() or member.isdev() or member.isfifo()
            or member.issparse() or member.linkname):
        fail("archive member %s is not a regular file. Nothing was restored." % member.name)
    if member.isdir() or member.type == tarfile.DIRTYPE:
        if rel != "blobs":
            fail("unexpected directory %s. Nothing was restored." % rel)
        return "dir"
    if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or not member.isreg():
        fail("archive member %s is not a regular file. Nothing was restored." % member.name)
    parts = rel.split("/")
    if rel in REQUIRED:
        return "file"
    if len(parts) == 2 and parts[0] == "blobs" and BLOB_NAME.fullmatch(parts[1]):
        return "file"
    fail("unexpected archive member %s. Nothing was restored." % rel)


def _safe_join(root, rel):
    root_real = os.path.realpath(root)
    target = os.path.normpath(os.path.join(root_real, rel))
    if target != root_real and not target.startswith(root_real + os.sep):
        fail("archive member escapes the stage. Nothing was restored.")
    return target


def _store_markers(dest):
    found = []
    for name in REQUIRED:
        if os.path.lexists(os.path.join(dest, name)):
            found.append(name)
    if os.path.lexists(os.path.join(dest, "blobs")):
        found.append("blobs")
    return found


def _extract(archive, stage):
    try:
        tar = tarfile.open(archive, "r:*")
    except (tarfile.TarError, OSError) as exc:
        fail("archive could not be read (%s). Nothing was restored." % exc)
    seen = set()
    with tar:
        for member in tar.getmembers():
            rel = _normalize(member.name)
            kind = _classify(member, rel)
            if rel in seen:
                fail("duplicate archive member %s. Nothing was restored." % rel)
            seen.add(rel)
            if kind == "dir":
                os.makedirs(_safe_join(stage, rel), exist_ok=True)
                continue
            target = _safe_join(stage, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            src = tar.extractfile(member)
            if src is None:
                fail("archive member %s has no data. Nothing was restored." % rel)
            _write_bytes(target, src.read())
    if "lab.sqlite" not in seen or "manifest.json" not in seen:
        fail("archive is missing lab.sqlite or manifest.json. Nothing was restored.")


def _publish(stage, dest, interrupt_before):
    published = []
    created_dest = False
    created_blobs = False
    blob_dir = os.path.join(dest, "blobs")
    try:
        if not os.path.lexists(dest):
            os.makedirs(dest)
            created_dest = True
        if os.path.islink(dest) or not os.path.isdir(dest):
            fail("refusing to restore into %s. Nothing was restored." % dest)
        markers = _store_markers(dest)
        if markers:
            fail("refusing to overwrite %s. Nothing was restored." % ", ".join(markers))
        names = []
        staged_blobs = os.path.join(stage, "blobs")
        if os.path.isdir(staged_blobs) and not os.path.islink(staged_blobs):
            for name in sorted(os.listdir(staged_blobs)):
                path = os.path.join(staged_blobs, name)
                if not BLOB_NAME.fullmatch(name) or not _regular_file(path):
                    fail("staged blob %s is not a regular hash file. Nothing was restored." % name)
                names.append("blobs/" + name)
        for required in REQUIRED:
            if not _regular_file(os.path.join(stage, required)):
                fail("staged %s is missing. Nothing was restored." % required)
            names.append(required)
        if any(name.startswith("blobs/") for name in names):
            if os.path.lexists(blob_dir):
                fail("refusing to overwrite blobs. Nothing was restored.")
            os.mkdir(blob_dir)
            created_blobs = True
        for rel in names:
            if interrupt_before == rel:
                raise RuntimeError("interrupted")
            _copy_no_follow(os.path.join(stage, rel), os.path.join(dest, rel))
            published.append(os.path.join(dest, rel))
    except BaseException:
        for path in reversed(published):
            try:
                if os.path.lexists(path) and not os.path.isdir(path):
                    os.remove(path)
            except OSError:
                pass
        if created_blobs:
            try:
                os.rmdir(blob_dir)
            except OSError:
                pass
        if created_dest:
            try:
                os.rmdir(dest)
            except OSError:
                pass
        raise


def _copy_no_follow(src, dst):
    _write_bytes(dst, _read_regular(src, src))


def restore_archive(archive, dest, interrupt_before=None):
    """Stage a backup, verify it, then publish. Dest is unchanged until publish."""
    if os.path.islink(archive) or not os.path.isfile(archive):
        fail("unsupported: archive is missing. Nothing was restored.")
    if os.path.lexists(dest):
        if os.path.islink(dest) or not os.path.isdir(dest):
            fail("refusing to restore into %s because it is not a directory. Nothing was restored." % dest)
        markers = _store_markers(dest)
        if markers:
            fail("refusing to overwrite %s. Nothing was restored." % ", ".join(markers))
    stage = tempfile.mkdtemp(prefix="hosted-restore-")
    try:
        _extract(archive, stage)
        verify(stage)
        if interrupt_before == "publish":
            raise RuntimeError("interrupted")
        _publish(stage, dest, interrupt_before)
    except SystemExit:
        raise
    except Exception as exc:
        if str(exc) == "interrupted":
            fail("restore was interrupted. Nothing was restored.")
        fail("restore failed (%s). Nothing was restored." % exc)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "backup":
        backup(sys.argv[2], sys.argv[3])
        return
    if len(sys.argv) == 3 and sys.argv[1] == "verify":
        verify(sys.argv[2])
        return
    if len(sys.argv) == 4 and sys.argv[1] == "restore":
        restore_archive(sys.argv[2], sys.argv[3])
        sys.stdout.write("restored into %s\n" % sys.argv[3])
        return
    fail("usage: snapshot.py backup ROOT DEST | snapshot.py verify DEST | snapshot.py restore ARCHIVE DEST")


if __name__ == "__main__":
    main()
