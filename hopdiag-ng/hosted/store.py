"""Evidence store. Bytes live in files named by SHA-256. Rows do not embed captures.

Identical bytes are stored once. Each submission keeps its own provenance row.
SQLite is the backend the tests run. schema.postgres.sql and pgstore.py are the
PostgreSQL shape. This process does not start PostgreSQL and does not contact
a live Supabase project.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
import zipfile


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _later(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))


class StoreError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Store:
    def __init__(self, root, max_running=2, queue_limit=8, max_store_bytes=512 << 20, lease_s=120):
        self.root = root
        self.blob_dir = os.path.join(root, "blobs")
        self.max_running = max_running
        self.queue_limit = queue_limit
        self.max_store_bytes = max_store_bytes
        self.lease_s = lease_s
        self.lock = threading.RLock()
        os.makedirs(self.blob_dir, exist_ok=True)
        self.db = sqlite3.connect(os.path.join(root, "lab.sqlite"), check_same_thread=False, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=5000")
        self._schema()
        self.sweep_partial_blobs()

    def _barrier(self, name):
        """Test-only pause. Production leaves HOSTED_TEST_BARRIER unset."""
        root = os.environ.get("HOSTED_TEST_BARRIER")
        if not root:
            return
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, name + ".ready"), "a", encoding="utf-8") as handle:
            handle.write("1\n")
        gate = os.path.join(root, name + ".go")
        while not os.path.exists(gate):
            time.sleep(0.01)

    def ping(self):
        with self.lock:
            self.db.execute("SELECT 1")
            return True

    def close(self):
        with self.lock:
            self.db.close()

    def _schema(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS contributors (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS devices (
          id TEXT PRIMARY KEY, label TEXT NOT NULL, transport TEXT NOT NULL,
          notes TEXT, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS firmware (
          id TEXT PRIMARY KEY, identity TEXT NOT NULL, sha256 TEXT,
          notes TEXT, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS evidence (
          id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, filename TEXT NOT NULL,
          size INTEGER NOT NULL, transport TEXT NOT NULL, evidence_class TEXT NOT NULL,
          class_is_operator_label INTEGER NOT NULL, clocks_json TEXT NOT NULL,
          manifest_json TEXT NOT NULL, contributor TEXT, owner_id TEXT, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, device_id TEXT, firmware_id TEXT, evidence_id TEXT,
          transport TEXT NOT NULL, state TEXT NOT NULL, clocks_json TEXT NOT NULL,
          created TEXT NOT NULL, closed TEXT);
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, evidence_id TEXT NOT NULL, status TEXT NOT NULL,
          ok INTEGER, stage TEXT, error TEXT, result_json TEXT,
          created TEXT NOT NULL, started TEXT, finished TEXT,
          cancel_requested INTEGER NOT NULL DEFAULT 0,
          lease_until TEXT, recover_count INTEGER NOT NULL DEFAULT 0,
          attempt_id TEXT);
        CREATE TABLE IF NOT EXISTS hypotheses (
          id TEXT PRIMARY KEY, statement TEXT NOT NULL, protocol_family TEXT,
          status TEXT NOT NULL, contributor TEXT, created TEXT NOT NULL,
          author_id TEXT, author_username TEXT, described_as TEXT);
        CREATE TABLE IF NOT EXISTS experiments (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, definition_json TEXT NOT NULL,
          hypothesis_id TEXT, status TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS findings (
          id TEXT PRIMARY KEY, experiment_id TEXT, job_id TEXT, summary TEXT NOT NULL,
          verification TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS accounts (
          id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, role TEXT NOT NULL,
          password_hash TEXT NOT NULL, disabled INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS auth_sessions (
          id TEXT PRIMARY KEY, account_id TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
          csrf TEXT NOT NULL, created TEXT NOT NULL, expires TEXT NOT NULL, last_seen TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit (
          id TEXT PRIMARY KEY, at TEXT NOT NULL, actor TEXT, action TEXT NOT NULL,
          target TEXT, detail TEXT, ip TEXT);
        CREATE INDEX IF NOT EXISTS evidence_sha ON evidence(sha256);
        CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, created);
        CREATE TABLE IF NOT EXISTS store_quota (
          id INTEGER PRIMARY KEY CHECK (id = 1),
          used_bytes INTEGER NOT NULL);
        """)
        self.db.commit()
        self._migrate()

    def _migrate(self):
        evidence_cols = {row[1] for row in self.db.execute("PRAGMA table_info(evidence)")}
        if "owner_id" not in evidence_cols:
            self.db.execute("ALTER TABLE evidence ADD COLUMN owner_id TEXT")
        job_cols = {row[1] for row in self.db.execute("PRAGMA table_info(jobs)")}
        if "lease_until" not in job_cols:
            self.db.execute("ALTER TABLE jobs ADD COLUMN lease_until TEXT")
        if "recover_count" not in job_cols:
            self.db.execute("ALTER TABLE jobs ADD COLUMN recover_count INTEGER NOT NULL DEFAULT 0")
        if "attempt_id" not in job_cols:
            self.db.execute("ALTER TABLE jobs ADD COLUMN attempt_id TEXT")
        hyp_cols = {row[1] for row in self.db.execute("PRAGMA table_info(hypotheses)")}
        if "author_id" not in hyp_cols:
            self.db.execute("ALTER TABLE hypotheses ADD COLUMN author_id TEXT")
        if "author_username" not in hyp_cols:
            self.db.execute("ALTER TABLE hypotheses ADD COLUMN author_username TEXT")
        if "described_as" not in hyp_cols:
            self.db.execute("ALTER TABLE hypotheses ADD COLUMN described_as TEXT")
        indexes = list(self.db.execute("PRAGMA index_list(evidence)"))
        for row in indexes:
            if not row[2]:
                continue
            names = [info[2] for info in self.db.execute("PRAGMA index_info(%s)" % row[1])]
            if names == ["sha256"]:
                self._drop_sha_unique()
                break
        self.db.commit()

    def _drop_sha_unique(self):
        """Older databases used one row per hash and dropped later provenance."""
        self.db.execute("ALTER TABLE evidence RENAME TO evidence_old")
        self.db.execute("""
            CREATE TABLE evidence (
              id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, filename TEXT NOT NULL,
              size INTEGER NOT NULL, transport TEXT NOT NULL, evidence_class TEXT NOT NULL,
              class_is_operator_label INTEGER NOT NULL, clocks_json TEXT NOT NULL,
              manifest_json TEXT NOT NULL, contributor TEXT, owner_id TEXT, created TEXT NOT NULL)
        """)
        old_cols = {row[1] for row in self.db.execute("PRAGMA table_info(evidence_old)")}
        owner = "owner_id" if "owner_id" in old_cols else "NULL"
        self.db.execute(
            """INSERT INTO evidence (id,sha256,filename,size,transport,evidence_class,
               class_is_operator_label,clocks_json,manifest_json,contributor,owner_id,created)
               SELECT id,sha256,filename,size,transport,evidence_class,
               class_is_operator_label,clocks_json,manifest_json,contributor,%s,created
               FROM evidence_old""" % owner
        )
        self.db.execute("DROP TABLE evidence_old")
        self.db.execute("CREATE INDEX IF NOT EXISTS evidence_sha ON evidence(sha256)")

    def sweep_partial_blobs(self):
        """Drop interrupted temp files and blobs that never got an evidence row.

        A crash after the file rename and before commit leaves a hash-named
        file with no row. It is not evidence. The quota is rebuilt from the
        rows that committed.
        """
        with self.lock:
            referenced = {row[0] for row in self.db.execute("SELECT DISTINCT sha256 FROM evidence")}
            used = 0
            for name in os.listdir(self.blob_dir):
                path = os.path.join(self.blob_dir, name)
                if os.path.islink(path):
                    continue
                if name.endswith(".tmp"):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                    continue
                if not os.path.isfile(path):
                    continue
                if len(name) == 64 and all(ch in "0123456789abcdef" for ch in name) and name not in referenced:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                    continue
                if name in referenced:
                    used += os.path.getsize(path)
            self.db.execute(
                "INSERT INTO store_quota (id, used_bytes) VALUES (1, ?) "
                "ON CONFLICT(id) DO UPDATE SET used_bytes=excluded.used_bytes",
                (used,),
            )
            self.db.commit()

    def _used_bytes(self):
        total = 0
        for name in os.listdir(self.blob_dir):
            path = os.path.join(self.blob_dir, name)
            if os.path.isfile(path) and not name.endswith(".tmp"):
                total += os.path.getsize(path)
        return total

    def put_blob(self, digest, content):
        with self.lock:
            own = not self.db.in_transaction
            if own:
                self.db.commit()
                self.db.execute("BEGIN IMMEDIATE")
            try:
                self._publish_blob_locked(digest, content)
                if own:
                    self.db.commit()
            except Exception:
                if own:
                    self.db.rollback()
                raise
            return os.path.join(self.blob_dir, digest)

    def _publish_blob_locked(self, digest, content):
        """Publish one blob. Caller holds the write transaction."""
        path = os.path.join(self.blob_dir, digest)
        if os.path.lexists(path):
            if os.path.islink(path) or not os.path.isfile(path):
                raise StoreError("stored bytes for %s are not a regular file. Nothing new was written." % digest, 409)
            with open(path, "rb") as handle:
                existing = handle.read()
            if existing != content:
                raise StoreError("SHA-256 %s is already stored with different bytes" % digest, 409)
            if hashlib.sha256(existing).hexdigest() != digest:
                raise StoreError("stored bytes for %s do not match the recorded SHA-256. Nothing new was written." % digest, 409)
            return False
        self.db.execute("INSERT INTO store_quota (id, used_bytes) VALUES (1, 0) ON CONFLICT(id) DO NOTHING")
        used = int(self.db.execute("SELECT used_bytes FROM store_quota WHERE id=1").fetchone()[0])
        if used + len(content) > self.max_store_bytes:
            raise StoreError("the evidence store is full. Nothing was stored.", 507)
        temporary = path + "." + uuid.uuid4().hex + ".tmp"
        try:
            with open(temporary, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except OSError as exc:
            try:
                os.remove(temporary)
            except OSError:
                pass
            if getattr(exc, "errno", None) == 28:
                raise StoreError("the disk is full. Nothing was stored.", 507) from exc
            raise StoreError("the evidence bytes could not be stored (%s). Nothing was stored." % exc, 507) from exc
        self.db.execute("UPDATE store_quota SET used_bytes = used_bytes + ? WHERE id=1", (len(content),))
        return True

    def read_blob(self, digest):
        with self.lock:
            path = os.path.join(self.blob_dir, digest)
            if not os.path.isfile(path):
                raise StoreError("stored bytes for %s are missing. They were not returned as evidence." % digest, 409)
            with open(path, "rb") as handle:
                data = handle.read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise StoreError("stored bytes for %s do not match the recorded SHA-256. They were not returned as evidence." % digest, 409)
            return data

    def add_evidence(self, digest, filename, content, transport, evidence_class, clocks, manifest, contributor=None, owner_id=None):
        with self.lock:
            if hashlib.sha256(content).hexdigest() != digest:
                raise StoreError("the SHA-256 does not match the original bytes. Nothing was stored.")
            self.db.commit()
            self.db.execute("BEGIN IMMEDIATE")
            try:
                self._publish_blob_locked(digest, content)
                item = {
                    "id": uuid.uuid4().hex,
                    "sha256": digest,
                    "filename": filename,
                    "size": len(content),
                    "transport": transport,
                    "evidence_class": evidence_class,
                    "class_is_operator_label": 1,
                    "clocks_json": json.dumps(clocks),
                    "manifest_json": json.dumps(manifest),
                    "contributor": contributor,
                    "owner_id": owner_id,
                    "created": _now(),
                }
                self.db.execute(
                    """INSERT INTO evidence (id,sha256,filename,size,transport,evidence_class,
                       class_is_operator_label,clocks_json,manifest_json,contributor,owner_id,created)
                       VALUES (:id,:sha256,:filename,:size,:transport,:evidence_class,
                       :class_is_operator_label,:clocks_json,:manifest_json,:contributor,:owner_id,:created)""",
                    item,
                )
                self.db.execute(
                    """INSERT INTO sessions (id,evidence_id,transport,state,clocks_json,created,closed)
                       VALUES (?,?,?,?,?,?,?)""",
                    (uuid.uuid4().hex, item["id"], transport, "closed", item["clocks_json"], item["created"], item["created"]),
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
            return item

    def list_evidence(self, owner_id=None):
        with self.lock:
            if owner_id is None:
                rows = self.db.execute(
                    "SELECT id,sha256,filename,size,transport,evidence_class,contributor,owner_id,created FROM evidence ORDER BY created"
                )
            else:
                rows = self.db.execute(
                    "SELECT id,sha256,filename,size,transport,evidence_class,contributor,owner_id,created FROM evidence WHERE owner_id=? ORDER BY created",
                    (owner_id,),
                )
            return [dict(row) for row in rows]

    def get_evidence(self, evidence_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
            if row is None:
                raise StoreError("unknown evidence", 404)
            return dict(row)

    def enqueue(self, evidence_id):
        with self.lock:
            self.db.commit()
            try:
                self.db.execute("BEGIN IMMEDIATE")
                row = self.db.execute("SELECT id FROM evidence WHERE id=?", (evidence_id,)).fetchone()
                if row is None:
                    self.db.rollback()
                    raise StoreError("unknown evidence", 404)
                active = self.db.execute("SELECT COUNT(*) AS n FROM jobs WHERE status IN ('queued','running')").fetchone()["n"]
                if active >= self.queue_limit:
                    self.db.rollback()
                    raise StoreError("the analysis queue is full. Wait for a job to finish.", 429)
                job = {
                    "id": uuid.uuid4().hex,
                    "evidence_id": evidence_id,
                    "status": "queued",
                    "stage": "queued",
                    "created": _now(),
                }
                self.db.execute(
                    "INSERT INTO jobs (id,evidence_id,status,stage,created,cancel_requested) VALUES (?,?,?,?,?,0)",
                    (job["id"], evidence_id, "queued", "queued", job["created"]),
                )
                self.db.commit()
            except StoreError:
                raise
            except sqlite3.OperationalError as exc:
                self.db.rollback()
                raise StoreError("the database was locked (%s). The job was not queued." % exc, 503) from exc
            return job

    def claim(self):
        with self.lock:
            self.db.commit()
            try:
                self.db.execute("BEGIN IMMEDIATE")
                running = self.db.execute("SELECT COUNT(*) AS n FROM jobs WHERE status='running'").fetchone()["n"]
                if running >= self.max_running:
                    self.db.commit()
                    return None
                row = self.db.execute(
                    """UPDATE jobs
                       SET status='running', stage='analyzing', started=?, lease_until=?, attempt_id=?
                       WHERE id=(
                         SELECT id FROM jobs
                         WHERE status='queued' AND cancel_requested=0
                         ORDER BY created LIMIT 1
                       )
                       AND status='queued' AND cancel_requested=0
                       RETURNING id, attempt_id""",
                    (_now(), _later(self.lease_s), uuid.uuid4().hex),
                ).fetchone()
                self.db.commit()
                return (row["id"], row["attempt_id"]) if row else None
            except sqlite3.OperationalError as exc:
                self.db.rollback()
                raise StoreError("the database was locked (%s). The job was not claimed twice." % exc, 503) from exc

    def claim_job(self, job_id):
        """Claim one specific queued job. Returns (job_id, attempt_id) or None."""
        with self.lock:
            self.db.commit()
            try:
                self.db.execute("BEGIN IMMEDIATE")
                running = self.db.execute("SELECT COUNT(*) AS n FROM jobs WHERE status='running'").fetchone()["n"]
                if running >= self.max_running:
                    self.db.commit()
                    return None
                row = self.db.execute(
                    """UPDATE jobs
                       SET status='running', stage='analyzing', started=?, lease_until=?, attempt_id=?
                       WHERE id=? AND status='queued' AND cancel_requested=0
                       RETURNING id, attempt_id""",
                    (_now(), _later(self.lease_s), uuid.uuid4().hex, job_id),
                ).fetchone()
                self.db.commit()
                return (row["id"], row["attempt_id"]) if row else None
            except sqlite3.OperationalError as exc:
                self.db.rollback()
                raise StoreError("the database was locked (%s). The job was not claimed twice." % exc, 503) from exc

    def heartbeat(self, job_id, attempt_id):
        """Extend the lease only for the attempt that still owns the job."""
        with self.lock:
            updated = self.db.execute(
                """UPDATE jobs SET lease_until=?
                   WHERE id=? AND status='running' AND attempt_id=?""",
                (_later(self.lease_s), job_id, attempt_id),
            )
            self.db.commit()
            return updated.rowcount == 1

    def recover_abandoned(self, max_recover=2):
        """Requeue an expired lease, or cancel a job the worker can never claim.

        Jobs left queued with cancel_requested=1 are not claimable and used to
        hold a queue slot forever. An update matches attempt_id so a stale
        recovery cannot clear a worker that still owns the row.
        """
        with self.lock:
            now = _now()
            self.db.commit()
            rows = list(self.db.execute(
                """SELECT id, recover_count, lease_until, cancel_requested, attempt_id
                   FROM jobs WHERE status='running'"""
            ).fetchall())
            expired = [row for row in rows if not (row["lease_until"] and row["lease_until"] > now)]
            if expired:
                self._barrier("recover")
            changed = 0
            self.db.execute("BEGIN IMMEDIATE")
            try:
                stuck = self.db.execute(
                    """UPDATE jobs SET status='cancelled', ok=0, stage='cancelled', finished=?, error=?
                       WHERE status='queued' AND cancel_requested=1""",
                    (now, "cancelled before the analyzer started. This is not a successful analysis."),
                )
                if stuck.rowcount and stuck.rowcount > 0:
                    changed += stuck.rowcount
                for row in expired:
                    if row["cancel_requested"]:
                        updated = self.db.execute(
                            """UPDATE jobs SET status='cancelled', ok=0, stage='cancelled', error=?, finished=?
                               WHERE id=? AND status='running' AND attempt_id IS ?
                                 AND (lease_until IS NULL OR lease_until <= ?)""",
                            ("cancelled after the worker stopped. This is not a successful analysis.", now, row["id"], row["attempt_id"], now),
                        )
                    else:
                        count = int(row["recover_count"] or 0)
                        if count >= max_recover:
                            updated = self.db.execute(
                                """UPDATE jobs SET status='failed', ok=0, stage='abandoned', error=?, finished=?
                                   WHERE id=? AND status='running' AND attempt_id IS ?
                                     AND (lease_until IS NULL OR lease_until <= ?)""",
                                ("abandoned by a worker and not restarted again. This is not a successful analysis.", now, row["id"], row["attempt_id"], now),
                            )
                        else:
                            updated = self.db.execute(
                                """UPDATE jobs SET status='queued', stage='requeued', recover_count=?,
                                   started=NULL, lease_until=NULL, attempt_id=NULL, error=?
                                   WHERE id=? AND status='running' AND attempt_id IS ?
                                     AND (lease_until IS NULL OR lease_until <= ?)""",
                                (count + 1, "requeued after the worker lease expired", row["id"], row["attempt_id"], now),
                            )
                    if updated.rowcount and updated.rowcount > 0:
                        changed += updated.rowcount
                self.db.commit()
            except sqlite3.OperationalError as exc:
                self.db.rollback()
                raise StoreError("the database was locked (%s). Recovery did not change a live lease." % exc, 503) from exc
            return changed

    def get_job(self, job_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise StoreError("unknown job", 404)
            item = dict(row)
            if item.get("result_json"):
                item["result"] = json.loads(item["result_json"])
            else:
                item["result"] = None
            return item

    def cancel_requested(self, job_id):
        with self.lock:
            row = self.db.execute("SELECT cancel_requested, status FROM jobs WHERE id=?", (job_id,)).fetchone()
            return bool(row and (row["cancel_requested"] or row["status"] == "cancelled"))

    def request_cancel(self, job_id):
        with self.lock:
            job = self.get_job(job_id)
            if job["status"] in ("succeeded", "failed", "cancelled"):
                return job
            self.db.commit()
            self._barrier("cancel")
            if job["status"] == "queued":
                self.db.execute(
                    """UPDATE jobs SET cancel_requested=1, status='cancelled', stage='cancelled', finished=?, error=?
                       WHERE id=? AND status='queued'""",
                    (_now(), "cancelled before the analyzer started", job_id),
                )
            else:
                self.db.execute(
                    """UPDATE jobs SET cancel_requested=1, stage='cancel-requested'
                       WHERE id=? AND status='running'""",
                    (job_id,),
                )
            self.db.commit()
            return self.get_job(job_id)

    def finish(self, job_id, result, attempt_id):
        """Record a result only for the attempt that still owns the running job."""
        with self.lock:
            row = self.db.execute(
                "SELECT status, cancel_requested, attempt_id FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
            if row is None:
                raise StoreError("unknown job", 404)
            if row["attempt_id"] != attempt_id or row["status"] != "running":
                return False
            if row["cancel_requested"]:
                self._finish_owned(job_id, attempt_id, "cancelled", "analysis cancelled. The original file was not modified.")
                return False
            self.db.commit()
            self._barrier("finish")
            ok = bool(result.get("ok"))
            status = "succeeded" if ok else "failed"
            updated = self.db.execute(
                """UPDATE jobs SET status=?, ok=?, stage=?, result_json=?, finished=?, error=?
                   WHERE id=? AND status='running' AND cancel_requested=0 AND attempt_id=?""",
                (status, 1 if ok else 0, status, json.dumps(result), _now(),
                 None if ok else "analyzer did not succeed", job_id, attempt_id),
            )
            self.db.commit()
            return updated.rowcount == 1

    def finish_error(self, job_id, message, cancelled=False, attempt_id=None):
        """Fail or cancel only the attempt that still owns the running job."""
        with self.lock:
            row = self.db.execute(
                "SELECT status, cancel_requested, attempt_id FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
            if row is None or attempt_id is None or row["attempt_id"] != attempt_id or row["status"] != "running":
                return False
            if cancelled or row["cancel_requested"]:
                self._finish_owned(job_id, attempt_id, "cancelled", message)
                return True
            updated = self.db.execute(
                """UPDATE jobs SET status='failed', ok=0, stage='failed', error=?, finished=?
                   WHERE id=? AND status='running' AND attempt_id=? AND cancel_requested=0""",
                (message, _now(), job_id, attempt_id),
            )
            self.db.commit()
            return updated.rowcount == 1

    def _finish_owned(self, job_id, attempt_id, status, message):
        self.db.execute(
            """UPDATE jobs SET status=?, ok=0, stage=?, error=?, finished=?
               WHERE id=? AND status='running' AND attempt_id=?""",
            (status, status, message, _now(), job_id, attempt_id),
        )
        self.db.commit()

    def list_hypotheses(self):
        with self.lock:
            return [dict(row) for row in self.db.execute("SELECT * FROM hypotheses ORDER BY created")]

    def list_findings(self):
        with self.lock:
            return [dict(row) for row in self.db.execute("SELECT * FROM findings ORDER BY created")]

    def list_jobs(self):
        with self.lock:
            return [dict(row) for row in self.db.execute(
                "SELECT id,evidence_id,status,ok,stage,error,created,started,finished FROM jobs ORDER BY created"
            )]

    def list_experiments(self):
        with self.lock:
            rows = []
            for row in self.db.execute(
                "SELECT id, name, hypothesis_id, status, created, definition_json FROM experiments ORDER BY created"
            ):
                item = dict(row)
                raw = item.pop("definition_json")
                try:
                    item["definition"] = json.loads(raw) if isinstance(raw, str) else raw
                except (TypeError, json.JSONDecodeError):
                    item["definition"] = None
                item["executed"] = False
                item["commands_sent"] = 0
                rows.append(item)
            return rows

    def operations(self):
        with self.lock:
            counts = {}
            for row in self.db.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status"):
                counts[row["status"]] = int(row["n"])
            used = int(self.db.execute("SELECT used_bytes FROM store_quota WHERE id=1").fetchone()[0])
        return {"jobs": counts, "used_bytes": used, "max_store_bytes": self.max_store_bytes}

    def add_hypothesis(self, statement, protocol_family, contributor=None, author_id=None,
                       author_username=None, described_as=None):
        """The author is the authenticated account. described_as is not attribution."""
        author_username = author_username or contributor
        with self.lock:
            item = {
                "id": uuid.uuid4().hex,
                "statement": statement,
                "protocol_family": protocol_family,
                "status": "proposed",
                "contributor": author_username,
                "author_id": author_id,
                "author_username": author_username,
                "described_as": described_as,
                "created": _now(),
            }
            self.db.execute(
                """INSERT INTO hypotheses
                   (id,statement,protocol_family,status,contributor,created,author_id,author_username,described_as)
                   VALUES (:id,:statement,:protocol_family,:status,:contributor,:created,:author_id,:author_username,:described_as)""",
                item,
            )
            self.db.commit()
            return item

    def add_experiment(self, name, definition, hypothesis_id):
        with self.lock:
            item = {
                "id": uuid.uuid4().hex,
                "name": name,
                "definition_json": json.dumps(definition),
                "hypothesis_id": hypothesis_id,
                "status": "proposed-not-run",
                "created": _now(),
            }
            self.db.execute(
                """INSERT INTO experiments (id,name,definition_json,hypothesis_id,status,created)
                   VALUES (:id,:name,:definition_json,:hypothesis_id,:status,:created)""",
                item,
            )
            self.db.commit()
            return item

    def add_finding(self, summary, job_id=None, experiment_id=None, verification="unverified"):
        with self.lock:
            item = {
                "id": uuid.uuid4().hex,
                "experiment_id": experiment_id,
                "job_id": job_id,
                "summary": summary,
                "verification": verification,
                "created": _now(),
            }
            self.db.execute(
                """INSERT INTO findings (id,experiment_id,job_id,summary,verification,created)
                   VALUES (:id,:experiment_id,:job_id,:summary,:verification,:created)""",
                item,
            )
            self.db.commit()
            return item

    def export_zip(self, destination, max_bytes=None):
        with self.lock:
            evidence = [dict(row) for row in self.db.execute("SELECT * FROM evidence")]
            blobs = {}
            total = 0
            for item in evidence:
                digest = item["sha256"]
                if digest in blobs:
                    continue
                data = self.read_blob(digest)
                total += len(data)
                if max_bytes is not None and total > max_bytes:
                    raise StoreError("export is larger than the configured limit. Nothing was exported.", 413)
                blobs[digest] = data
            manifest = {
                "evidence": evidence,
                "jobs": [dict(row) for row in self.db.execute(
                    "SELECT id,evidence_id,status,ok,stage,error,created,started,finished,cancel_requested,recover_count FROM jobs"
                )],
                "hypotheses": [dict(row) for row in self.db.execute("SELECT * FROM hypotheses")],
                "experiments": [dict(row) for row in self.db.execute("SELECT * FROM experiments")],
                "findings": [dict(row) for row in self.db.execute("SELECT * FROM findings")],
                "note": "Raw bytes are the blob files named by SHA-256. They are not embedded in the rows. One blob may belong to more than one submission.",
            }
            temporary = destination + "." + uuid.uuid4().hex + ".tmp"
            try:
                with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                    archive.writestr("manifest.json", json.dumps(manifest, indent=1, default=str))
                    for digest, content in blobs.items():
                        archive.writestr("blobs/" + digest, content)
                if max_bytes is not None and os.path.getsize(temporary) > max_bytes:
                    raise StoreError("export is larger than the configured limit. Nothing was exported.", 413)
                os.replace(temporary, destination)
            except Exception:
                try:
                    os.remove(temporary)
                except OSError:
                    pass
                raise
            return destination

    def create_account(self, username, password_hash, role):
        with self.lock:
            if role not in ("admin", "researcher", "contributor"):
                raise StoreError("unknown role")
            if self.db.execute("SELECT 1 FROM accounts WHERE username=?", (username,)).fetchone():
                raise StoreError("that account already exists", 409)
            item = {"id": uuid.uuid4().hex, "username": username, "role": role,
                    "password_hash": password_hash, "disabled": 0, "created": _now()}
            self.db.execute(
                """INSERT INTO accounts (id,username,role,password_hash,disabled,created)
                   VALUES (:id,:username,:role,:password_hash,:disabled,:created)""",
                item,
            )
            self.db.commit()
            return {"id": item["id"], "username": username, "role": role, "created": item["created"]}

    def count_accounts(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) AS n FROM accounts").fetchone()["n"]

    def account_by_username(self, username):
        with self.lock:
            row = self.db.execute("SELECT * FROM accounts WHERE username=?", (username,)).fetchone()
            return dict(row) if row else None

    def account_by_id(self, account_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
            return dict(row) if row else None

    def create_auth_session(self, account_id, token_hash, csrf, ttl_s=43200):
        with self.lock:
            item = {
                "id": uuid.uuid4().hex,
                "account_id": account_id,
                "token_hash": token_hash,
                "csrf": csrf,
                "created": _now(),
                "expires": _later(ttl_s),
                "last_seen": _now(),
            }
            self.db.execute(
                """INSERT INTO auth_sessions (id,account_id,token_hash,csrf,created,expires,last_seen)
                   VALUES (:id,:account_id,:token_hash,:csrf,:created,:expires,:last_seen)""",
                item,
            )
            self.db.commit()
            return item

    def auth_session(self, token_hash):
        with self.lock:
            row = self.db.execute(
                """SELECT s.*, a.username, a.role, a.disabled FROM auth_sessions s
                   JOIN accounts a ON a.id=s.account_id WHERE s.token_hash=?""",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            item = dict(row)
            if item["disabled"] or item["expires"] < _now():
                return None
            self.db.execute("UPDATE auth_sessions SET last_seen=? WHERE id=?", (_now(), item["id"]))
            self.db.commit()
            return item

    def delete_auth_session(self, token_hash):
        with self.lock:
            self.db.execute("DELETE FROM auth_sessions WHERE token_hash=?", (token_hash,))
            self.db.commit()

    def audit(self, actor, action, target=None, detail=None, ip=None):
        with self.lock:
            item = {
                "id": uuid.uuid4().hex, "at": _now(), "actor": actor, "action": action,
                "target": target, "detail": detail, "ip": ip,
            }
            self.db.execute(
                """INSERT INTO audit (id,at,actor,action,target,detail,ip)
                   VALUES (:id,:at,:actor,:action,:target,:detail,:ip)""",
                item,
            )
            self.db.commit()
            return item

    def list_audit(self, limit=100):
        with self.lock:
            return [dict(row) for row in self.db.execute(
                "SELECT id,at,actor,action,target,detail,ip FROM audit ORDER BY at DESC LIMIT ?", (limit,)
            )]
