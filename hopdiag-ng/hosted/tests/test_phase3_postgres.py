#!/usr/bin/env python3
"""PostgreSQL store checks.

Without HOSTED_DATABASE_URL this process does not claim a database pass.
REQUIRE_POSTGRES=1 (CI) makes a missing or unreachable database a failure.
"""

import hashlib
import os
import shutil
import sys
import tempfile
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HOSTED)

import pgstore  # noqa: E402
import snapshot  # noqa: E402
from store import StoreError  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def refuse_without_sqlite():
    root = tempfile.mkdtemp(prefix="phase3-pg-closed-")
    try:
        try:
            pgstore.PostgresStore("postgresql://lab:lab@127.0.0.1:1/none", root)
            return False
        except pgstore.PostgresUnavailable as exc:
            return (
                "SQLite was not used as a substitute" in str(exc)
                and not os.path.exists(os.path.join(root, "lab.sqlite"))
            )
    finally:
        shutil.rmtree(root, ignore_errors=True)


def add(store, content, owner):
    digest = hashlib.sha256(content).hexdigest()
    return store.add_evidence(digest, "c.lines", content, "replay", "contributor", {}, {"sha": digest}, "ada", owner)


def live(url):
    import psycopg

    name = "p3_" + uuid.uuid4().hex[:12]
    admin = psycopg.connect(url, connect_timeout=5)
    admin.execute("CREATE SCHEMA %s" % name)
    admin.commit()
    root = tempfile.mkdtemp(prefix="phase3-pg-")
    stores = []
    try:
        store = pgstore.PostgresStore(url, root, max_store_bytes=10, queue_limit=1, search_path=name)
        stores.append(store)
        pgstore.apply_schema(store.conn)
        quota = store.conn.execute("SELECT COUNT(*) AS n FROM store_quota").fetchone()["n"]
        check(quota == 1, "applying the schema twice leaves one quota row")
        first = add(store, b"abc", "owner-a")
        second = add(store, b"abc", "owner-b")
        used = int(store.conn.execute("SELECT used_bytes FROM store_quota WHERE id=1").fetchone()["used_bytes"])
        check(first["id"] != second["id"] and used == 3, "two submissions share one blob and one quota charge")
        check(len(store.list_evidence("owner-a")) == 1, "owner filter hides the other submission")
        try:
            add(store, b"0123456789X", "owner-a")
            check(False, "quota rejects a blob past the cap")
        except StoreError as exc:
            check(exc.status == 507, "quota rejects a blob past the cap")
        queued = store.enqueue(first["id"])
        other = pgstore.PostgresStore(url, root, queue_limit=1, search_path=name)
        stores.append(other)
        try:
            other.enqueue(second["id"])
            check(False, "a second connection hits the queue limit")
        except StoreError as exc:
            check(exc.status == 429, "a second connection hits the queue limit")
        claimed = store.claim()
        again = other.claim()
        check(claimed is not None and again is None and claimed[0] == queued["id"], "only one worker claims the queued job")
        job_id, attempt = claimed
        check(store.finish(job_id, {"ok": True}, "stale-attempt") is False, "a stale attempt cannot finish the job")
        check(store.heartbeat(job_id, attempt) is True, "the owning attempt can extend the lease")
        check(store.recover_abandoned() == 0, "recovery does not clear a fresh heartbeat")
        fresh = store.get_job(job_id)
        check(fresh["status"] == "running" and fresh["attempt_id"] == attempt, "the job stays on the same attempt")
        check(store.finish(job_id, {"ok": True}, attempt) is True, "the owning attempt can finish")
        cancelled = store.request_cancel(job_id)
        check(
            cancelled["status"] == "succeeded" and cancelled["cancel_requested"] is False,
            "a late cancel does not rewrite a succeeded job",
        )
        dest = tempfile.mkdtemp(prefix="phase3-pg-export-")
        try:
            store.export_portable(dest)
            rows = snapshot.verify(dest)
            check(len(rows) == 2, "the portable export verifies")
            blob = open(os.path.join(dest, "blobs", hashlib.sha256(b"abc").hexdigest()), "rb").read()
            check(blob == b"abc", "the exported blob is the original bytes")
        finally:
            shutil.rmtree(dest, ignore_errors=True)
    finally:
        for item in stores:
            item.close()
        admin.execute("DROP SCHEMA IF EXISTS %s CASCADE" % name)
        admin.commit()
        admin.close()
        shutil.rmtree(root, ignore_errors=True)


def main():
    schema = open(os.path.join(HOSTED, "schema.postgres.sql"), encoding="utf-8").read()
    check("ON CONFLICT" not in schema and "bytea" not in schema, "the schema file still does not collapse rows or embed captures")
    check("ON CONFLICT" not in pgstore.INSERT_EVIDENCE, "the evidence insert still does not collapse provenance")
    check(refuse_without_sqlite(), "an unreachable URL does not create lab.sqlite")
    url = os.environ.get("HOSTED_DATABASE_URL", "").strip()
    required = os.environ.get("REQUIRE_POSTGRES") == "1"
    if not url:
        print("SKIP: HOSTED_DATABASE_URL is unset. PostgreSQL was not contacted. This is not a pass against PostgreSQL.")
        if required:
            print("FAIL: REQUIRE_POSTGRES=1")
            sys.exit(1)
        sys.exit(1 if fails else 0)
    try:
        pgstore.probe(url)
    except pgstore.PostgresUnavailable as exc:
        print("FAIL: PostgreSQL was not reachable: %s" % exc)
        sys.exit(1)
    live(url)
    if fails:
        print("PHASE3 POSTGRES FAILED")
        sys.exit(1)
    print("PHASE3 POSTGRES PASSED")


if __name__ == "__main__":
    main()
