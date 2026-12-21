"""PostgreSQL metadata with blobs stored as files named by SHA-256.

Connecting is fail-closed. If the server cannot be reached this module does not
open SQLite instead. The HTTP API does not use this class. A disposable
PostgreSQL service, not a live Supabase project, is the execution record.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone

from store import StoreError


class PostgresUnavailable(StoreError):
    def __init__(self, message):
        super().__init__(message, 503)


SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.postgres.sql")

INSERT_EVIDENCE = """
INSERT INTO evidence (
  id, sha256, filename, size, transport, evidence_class, class_is_operator_label,
  clocks_json, manifest_json, contributor, owner_id, created
) VALUES (
  %(id)s, %(sha256)s, %(filename)s, %(size)s, %(transport)s, %(evidence_class)s, true,
  %(clocks_json)s::jsonb, %(manifest_json)s::jsonb, %(contributor)s, %(owner_id)s, %(created)s
)
"""


def probe(url, connect_timeout=3):
    """Open and close one connection. Never creates a SQLite file."""
    try:
        import psycopg
    except ImportError as exc:
        raise PostgresUnavailable(
            "psycopg is not installed. PostgreSQL was not contacted and SQLite was not used as a substitute."
        ) from exc
    try:
        conn = psycopg.connect(url, connect_timeout=connect_timeout)
    except Exception as exc:
        raise PostgresUnavailable(
            "PostgreSQL is not reachable (%s). Nothing was stored and SQLite was not used as a substitute."
            % exc
        ) from exc
    conn.close()
    return True


def apply_schema(conn):
    """Run schema.postgres.sql one statement at a time.

    psycopg 3 rejects a multi-statement script in a single execute.
    """
    script = open(SCHEMA, encoding="utf-8").read()
    statements = []
    buf = []
    for line in script.splitlines():
        if line.strip().startswith("--"):
            continue
        buf.append(line)
        if line.rstrip().endswith(";"):
            statements.append("\n".join(buf))
            buf = []
    with conn.cursor() as cur:
        for statement in statements:
            if statement.strip():
                cur.execute(statement)
    conn.commit()


_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _connect(url, search_path=None):
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise PostgresUnavailable(
            "psycopg is not installed. PostgreSQL was not contacted and SQLite was not used as a substitute."
        ) from exc
    try:
        conn = psycopg.connect(url, connect_timeout=5, row_factory=dict_row, autocommit=True)
    except Exception as exc:
        raise PostgresUnavailable(
            "PostgreSQL is not reachable (%s). Nothing was stored and SQLite was not used as a substitute."
            % exc
        ) from exc
    if search_path is not None:
        if not _IDENT.fullmatch(search_path):
            conn.close()
            raise PostgresUnavailable("invalid PostgreSQL search_path. SQLite was not used as a substitute.")
        conn.execute("SET search_path TO %s" % search_path)
    # Lease text is compared in UTC. Do not inherit the server time zone.
    # Autocommit keeps a read from holding an advisory lock across the next call.
    conn.execute("SET TIME ZONE 'UTC'")
    conn.execute("SET lock_timeout = '5s'")
    conn.execute("SET statement_timeout = '30s'")
    return conn


def remember_blob(conn, digest, size, created):
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO blobs (sha256, size, created) VALUES (%s, %s, %s)
               ON CONFLICT (sha256) DO NOTHING""",
            (digest, size, created),
        )
    conn.commit()


def insert_submission(conn, item):
    """Always inserts a provenance row. Does not merge submissions that share a hash."""
    with conn.cursor() as cur:
        cur.execute(INSERT_EVIDENCE, item)
    conn.commit()


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _later(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))


class PostgresStore:
    """PostgreSQL metadata with blobs on the local filesystem.

    This is not Supabase and it does not open SQLite when the connection fails.
    """

    def __init__(self, url, blob_root, max_store_bytes=512 << 20, queue_limit=8, max_running=2, lease_s=120, search_path=None):
        self.url = url
        self.max_store_bytes = max_store_bytes
        self.queue_limit = queue_limit
        self.max_running = max_running
        self.lease_s = lease_s
        self.conn = _connect(url, search_path)
        self.blob_dir = os.path.join(blob_root, "blobs")
        os.makedirs(self.blob_dir, exist_ok=True)
        apply_schema(self.conn)

    def close(self):
        self.conn.close()

    def add_evidence(self, digest, filename, content, transport, evidence_class, clocks, manifest, contributor=None, owner_id=None):
        import hashlib
        import os
        import uuid
        if hashlib.sha256(content).hexdigest() != digest:
            raise StoreError("the SHA-256 does not match the original bytes. Nothing was stored.")
        item = {
            "id": uuid.uuid4().hex,
            "sha256": digest,
            "filename": filename,
            "size": len(content),
            "transport": transport,
            "evidence_class": evidence_class,
            "clocks_json": json.dumps(clocks),
            "manifest_json": json.dumps(manifest),
            "contributor": contributor,
            "owner_id": owner_id,
            "created": _now(),
        }
        with self.conn.transaction():
            self.conn.execute("SELECT pg_advisory_xact_lock(%s)", (861245,))
            path = os.path.join(self.blob_dir, digest)
            if not os.path.isfile(path):
                used = int(self.conn.execute("SELECT used_bytes FROM store_quota WHERE id=1 FOR UPDATE").fetchone()["used_bytes"])
                if used + len(content) > self.max_store_bytes:
                    raise StoreError("the evidence store is full. Nothing was stored.", 507)
                temporary = path + ".tmp"
                with open(temporary, "wb") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, path)
                self.conn.execute("UPDATE store_quota SET used_bytes = used_bytes + %s WHERE id=1", (len(content),))
            self.conn.execute(
                "INSERT INTO blobs (sha256, size, created) VALUES (%s, %s, %s) ON CONFLICT (sha256) DO NOTHING",
                (digest, len(content), item["created"]),
            )
            self.conn.execute(INSERT_EVIDENCE, item)
        item["commands_enabled"] = False
        return item

    def list_evidence(self, owner_id=None):
        if owner_id is None:
            rows = self.conn.execute(
                "SELECT id,sha256,filename,size,transport,evidence_class,contributor,owner_id,created FROM evidence ORDER BY created"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT id,sha256,filename,size,transport,evidence_class,contributor,owner_id,created FROM evidence WHERE owner_id=%s ORDER BY created",
                (owner_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def enqueue(self, evidence_id):
        import uuid
        with self.conn.transaction():
            self.conn.execute("SELECT pg_advisory_xact_lock(%s)", (861246,))
            found = self.conn.execute("SELECT id FROM evidence WHERE id=%s", (evidence_id,)).fetchone()
            if found is None:
                raise StoreError("unknown evidence", 404)
            active = self.conn.execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE status IN ('queued','running')"
            ).fetchone()["n"]
            if active >= self.queue_limit:
                raise StoreError("the analysis queue is full. Wait for a job to finish.", 429)
            job = {"id": uuid.uuid4().hex, "evidence_id": evidence_id, "status": "queued", "created": _now()}
            self.conn.execute(
                """INSERT INTO jobs (id,evidence_id,status,stage,created,cancel_requested)
                   VALUES (%s,%s,'queued','queued',%s,false)""",
                (job["id"], evidence_id, job["created"]),
            )
        return job

    def claim(self):
        import uuid
        with self.conn.transaction():
            self.conn.execute("SELECT pg_advisory_xact_lock(%s)", (861247,))
            running = self.conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE status='running'").fetchone()["n"]
            if running >= self.max_running:
                return None
            attempt = uuid.uuid4().hex
            row = self.conn.execute(
                """UPDATE jobs
                   SET status='running', stage='analyzing', started=%s, lease_until=%s, attempt_id=%s
                   WHERE id=(
                     SELECT id FROM jobs
                     WHERE status='queued' AND cancel_requested=false
                     ORDER BY created LIMIT 1
                     FOR UPDATE SKIP LOCKED
                   )
                   AND status='queued' AND cancel_requested=false
                   RETURNING id, attempt_id""",
                (_now(), _later(self.lease_s), attempt),
            ).fetchone()
        if not row:
            return None
        return (row["id"], row["attempt_id"])

    def heartbeat(self, job_id, attempt_id):
        with self.conn.transaction():
            cur = self.conn.execute(
                """UPDATE jobs SET lease_until=%s
                   WHERE id=%s AND status='running' AND attempt_id=%s""",
                (_later(self.lease_s), job_id, attempt_id),
            )
            return cur.rowcount == 1

    def finish(self, job_id, result, attempt_id):
        import json as _json
        ok = bool(result.get("ok"))
        status = "succeeded" if ok else "failed"
        with self.conn.transaction():
            cur = self.conn.execute(
                """UPDATE jobs SET status=%s, ok=%s, stage=%s, result_json=%s::jsonb, finished=%s, error=%s
                   WHERE id=%s AND status='running' AND cancel_requested=false AND attempt_id=%s""",
                (status, ok, status, _json.dumps(result), _now(), None if ok else "analyzer did not succeed", job_id, attempt_id),
            )
            return cur.rowcount == 1

    def request_cancel(self, job_id):
        with self.conn.transaction():
            row = self.conn.execute("SELECT status FROM jobs WHERE id=%s", (job_id,)).fetchone()
            if row is None:
                raise StoreError("unknown job", 404)
            if row["status"] == "queued":
                self.conn.execute(
                    """UPDATE jobs SET cancel_requested=true, status='cancelled', stage='cancelled', finished=%s, error=%s
                       WHERE id=%s AND status='queued'""",
                    (_now(), "cancelled before the analyzer started", job_id),
                )
            elif row["status"] == "running":
                self.conn.execute(
                    """UPDATE jobs SET cancel_requested=true, stage='cancel-requested'
                       WHERE id=%s AND status='running'""",
                    (job_id,),
                )
        return self.get_job(job_id)

    def recover_abandoned(self, max_recover=2):
        now = _now()
        changed = 0
        with self.conn.transaction():
            rows = self.conn.execute(
                "SELECT id, recover_count, lease_until, cancel_requested, attempt_id FROM jobs WHERE status='running'"
            ).fetchall()
            for row in rows:
                lease = row["lease_until"]
                if isinstance(lease, datetime):
                    if lease.tzinfo is None:
                        lease = lease.replace(tzinfo=timezone.utc)
                    lease_text = lease.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                else:
                    lease_text = str(lease or "")
                if lease_text and lease_text > now:
                    continue
                if row["cancel_requested"]:
                    cur = self.conn.execute(
                        """UPDATE jobs SET status='cancelled', ok=false, stage='cancelled', error=%s, finished=%s
                           WHERE id=%s AND status='running' AND attempt_id IS NOT DISTINCT FROM %s
                             AND (lease_until IS NULL OR lease_until <= %s)""",
                        ("cancelled after the worker stopped. This is not a successful analysis.", now, row["id"], row["attempt_id"], now),
                    )
                else:
                    count = int(row["recover_count"] or 0)
                    if count >= max_recover:
                        cur = self.conn.execute(
                            """UPDATE jobs SET status='failed', ok=false, stage='abandoned', error=%s, finished=%s
                               WHERE id=%s AND status='running' AND attempt_id IS NOT DISTINCT FROM %s
                                 AND (lease_until IS NULL OR lease_until <= %s)""",
                            ("abandoned by a worker and not restarted again. This is not a successful analysis.", now, row["id"], row["attempt_id"], now),
                        )
                    else:
                        cur = self.conn.execute(
                            """UPDATE jobs SET status='queued', stage='requeued', recover_count=%s,
                               started=NULL, lease_until=NULL, attempt_id=NULL, error=%s
                               WHERE id=%s AND status='running' AND attempt_id IS NOT DISTINCT FROM %s
                                 AND (lease_until IS NULL OR lease_until <= %s)""",
                            (count + 1, "requeued after the worker lease expired", row["id"], row["attempt_id"], now),
                        )
                changed += cur.rowcount
        return changed

    def get_job(self, job_id):
        row = self.conn.execute("SELECT * FROM jobs WHERE id=%s", (job_id,)).fetchone()
        if row is None:
            raise StoreError("unknown job", 404)
        item = dict(row)
        if item.get("result_json"):
            item["result"] = item["result_json"] if isinstance(item["result_json"], dict) else json.loads(item["result_json"])
        else:
            item["result"] = None
        return item

    def export_portable(self, dest):
        """Write the sqlite snapshot layout. This is a row copy, not a pg_basebackup."""
        import os
        import sqlite3
        os.makedirs(os.path.join(dest, "blobs"), exist_ok=True)
        rows = self.conn.execute(
            """SELECT id, sha256, filename, size, transport, evidence_class, contributor, owner_id,
                      created::text AS created, clocks_json::text AS clocks_json,
                      manifest_json::text AS manifest_json
               FROM evidence ORDER BY created"""
        ).fetchall()
        db = sqlite3.connect(os.path.join(dest, "lab.sqlite"))
        db.execute(
            """CREATE TABLE evidence (
               id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, filename TEXT NOT NULL,
               size INTEGER NOT NULL, transport TEXT NOT NULL, evidence_class TEXT NOT NULL,
               class_is_operator_label INTEGER NOT NULL, clocks_json TEXT NOT NULL,
               manifest_json TEXT NOT NULL, contributor TEXT, owner_id TEXT, created TEXT NOT NULL)"""
        )
        copied = []
        seen = set()
        for row in rows:
            db.execute(
                """INSERT INTO evidence (id,sha256,filename,size,transport,evidence_class,class_is_operator_label,
                   clocks_json,manifest_json,contributor,owner_id,created)
                   VALUES (?,?,?,?,?,?,1,?,?,?,?,?)""",
                (row["id"], row["sha256"], row["filename"], row["size"], row["transport"], row["evidence_class"],
                 row["clocks_json"], row["manifest_json"], row["contributor"], row["owner_id"], row["created"]),
            )
            if row["sha256"] not in seen:
                seen.add(row["sha256"])
                src = os.path.join(self.blob_dir, row["sha256"])
                dest_blob = os.path.join(dest, "blobs", row["sha256"])
                temporary = dest_blob + ".partial"
                with open(src, "rb") as inp, open(temporary, "wb") as out:
                    while True:
                        chunk = inp.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(temporary, dest_blob)
                copied.append(row["sha256"])
        db.commit()
        db.close()
        manifest = {
            "manifest_version": 1,
            "evidence": len(rows),
            "blobs": sorted(copied),
            "integrity": "ok",
            "store": "postgres-export",
            "note": "Rows copied out of PostgreSQL into SQLite for a portable check. Not a Supabase backup.",
        }
        with open(os.path.join(dest, "manifest.json"), "w", encoding="utf-8") as handle:
            json.dump(manifest, handle)
            handle.write("\n")
        return dest

