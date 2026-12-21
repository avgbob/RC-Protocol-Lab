"""Evidence store. Bytes live in files named by SHA-256. Rows do not embed captures.

SQLite is the store the tests run. schema.postgres.sql is the same model for
PostgreSQL and for a Supabase Postgres database. This environment did not
start PostgreSQL.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
import zipfile


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class StoreError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Store:
    def __init__(self, root, max_running=2, queue_limit=8):
        self.root = root
        self.blob_dir = os.path.join(root, "blobs")
        self.max_running = max_running
        self.queue_limit = queue_limit
        self.lock = threading.RLock()
        os.makedirs(self.blob_dir, exist_ok=True)
        self.db = sqlite3.connect(os.path.join(root, "lab.sqlite"), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self._schema()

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
          id TEXT PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE, filename TEXT NOT NULL,
          size INTEGER NOT NULL, transport TEXT NOT NULL, evidence_class TEXT NOT NULL,
          class_is_operator_label INTEGER NOT NULL, clocks_json TEXT NOT NULL,
          manifest_json TEXT NOT NULL, contributor TEXT, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, device_id TEXT, firmware_id TEXT, evidence_id TEXT,
          transport TEXT NOT NULL, state TEXT NOT NULL, clocks_json TEXT NOT NULL,
          created TEXT NOT NULL, closed TEXT);
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, evidence_id TEXT NOT NULL, status TEXT NOT NULL,
          ok INTEGER, stage TEXT, error TEXT, result_json TEXT,
          created TEXT NOT NULL, started TEXT, finished TEXT,
          cancel_requested INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS hypotheses (
          id TEXT PRIMARY KEY, statement TEXT NOT NULL, protocol_family TEXT,
          status TEXT NOT NULL, contributor TEXT, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS experiments (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, definition_json TEXT NOT NULL,
          hypothesis_id TEXT, status TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS findings (
          id TEXT PRIMARY KEY, experiment_id TEXT, job_id TEXT, summary TEXT NOT NULL,
          verification TEXT NOT NULL, created TEXT NOT NULL);
        """)
        self.db.commit()

    def put_blob(self, digest, content):
        with self.lock:
            path = os.path.join(self.blob_dir, digest)
            if os.path.exists(path):
                with open(path, "rb") as handle:
                    existing = handle.read()
                if existing != content:
                    raise StoreError("SHA-256 %s is already stored with different bytes" % digest, 409)
                return path
            temporary = "%s.%s.tmp" % (path, uuid.uuid4().hex)        # unique: API and worker may be two processes
            with open(temporary, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            return path

    def read_blob(self, digest):
        with self.lock:
            path = os.path.join(self.blob_dir, digest)
            with open(path, "rb") as handle:
                return handle.read()

    def add_evidence(self, digest, filename, content, transport, evidence_class, clocks, manifest, contributor=None):
        with self.lock:
            self.put_blob(digest, content)
            row = self.db.execute("SELECT * FROM evidence WHERE sha256=?", (digest,)).fetchone()
            if row:
                return dict(row)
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
                "created": _now(),
            }
            self.db.execute(
                """INSERT INTO evidence (id,sha256,filename,size,transport,evidence_class,
                   class_is_operator_label,clocks_json,manifest_json,contributor,created)
                   VALUES (:id,:sha256,:filename,:size,:transport,:evidence_class,
                   :class_is_operator_label,:clocks_json,:manifest_json,:contributor,:created)""",
                item,
            )
            self.db.execute(
                """INSERT INTO sessions (id,evidence_id,transport,state,clocks_json,created,closed)
                   VALUES (?,?,?,?,?,?,?)""",
                (uuid.uuid4().hex, item["id"], transport, "closed", item["clocks_json"], item["created"], item["created"]),
            )
            self.db.commit()
            return item

    def list_evidence(self):
        with self.lock:
            return [dict(row) for row in self.db.execute("SELECT id,sha256,filename,size,transport,evidence_class,created FROM evidence ORDER BY created")]

    def get_evidence(self, evidence_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
            if row is None:
                raise StoreError("unknown evidence", 404)
            return dict(row)

    def enqueue(self, evidence_id):
        with self.lock:
            self.get_evidence(evidence_id)
            active = self.db.execute("SELECT COUNT(*) AS n FROM jobs WHERE status IN ('queued','running')").fetchone()["n"]
            if active >= self.queue_limit:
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
            return job

    def claim(self):
        with self.lock:
            row = self.db.execute(
                "SELECT id FROM jobs WHERE status='queued' ORDER BY created LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            running = self.db.execute("SELECT COUNT(*) AS n FROM jobs WHERE status='running'").fetchone()["n"]
            if running >= self.max_running:
                return None
            updated = self.db.execute(
                "UPDATE jobs SET status='running', stage='analyzing', started=? WHERE id=? AND status='queued'",
                (_now(), row["id"]),
            )
            self.db.commit()
            if updated.rowcount != 1:
                return None
            return row["id"]

    def recover_stale(self, older_than_s):
        """Jobs left 'running' by a worker that died (or a restart) never finish by themselves and would hold a run
        slot and a queue slot for ever. Fail those that started more than older_than_s ago, with the reason."""
        cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - older_than_s))
        with self.lock:
            cur = self.db.execute(
                "UPDATE jobs SET status='failed', ok=0, stage='failed', finished=?, "
                "error='worker stopped or restarted while the job was running; nothing was stored' "
                "WHERE status='running' AND started < ?", (_now(), cutoff))
            self.db.commit()
            return cur.rowcount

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
            self.db.execute(
                "UPDATE jobs SET cancel_requested=1, stage='cancel-requested' WHERE id=?",
                (job_id,),
            )
            if job["status"] == "queued":
                self.db.execute(
                    "UPDATE jobs SET status='cancelled', stage='cancelled', finished=?, error=? WHERE id=? AND status='queued'",
                    (_now(), "cancelled before the analyzer started", job_id),
                )
            self.db.commit()
            return self.get_job(job_id)

    def finish(self, job_id, result):
        with self.lock:
            if self.cancel_requested(job_id):
                self._cancelled(job_id)
                return
            ok = bool(result.get("ok"))
            status = "succeeded" if ok else "failed"
            self.db.execute(
                "UPDATE jobs SET status=?, ok=?, stage=?, result_json=?, finished=?, error=? WHERE id=?",
                (status, 1 if ok else 0, status, json.dumps(result), _now(), None if ok else "analyzer did not succeed", job_id),
            )
            self.db.commit()

    def finish_error(self, job_id, message, cancelled=False):
        with self.lock:
            if cancelled or self.cancel_requested(job_id):
                self._cancelled(job_id, message)
                return
            self.db.execute(
                "UPDATE jobs SET status='failed', ok=0, stage='failed', error=?, finished=? WHERE id=?",
                (message, _now(), job_id),
            )
            self.db.commit()

    def _cancelled(self, job_id, message="analysis cancelled. The original file was not modified."):
        self.db.execute(
            "UPDATE jobs SET status='cancelled', ok=0, stage='cancelled', error=?, finished=? WHERE id=? AND status!='cancelled'",
            (message, _now(), job_id),
        )
        self.db.commit()

    def add_hypothesis(self, statement, protocol_family, contributor):
        with self.lock:
            item = {
                "id": uuid.uuid4().hex,
                "statement": statement,
                "protocol_family": protocol_family,
                "status": "proposed",
                "contributor": contributor,
                "created": _now(),
            }
            self.db.execute(
                """INSERT INTO hypotheses (id,statement,protocol_family,status,contributor,created)
                   VALUES (:id,:statement,:protocol_family,:status,:contributor,:created)""",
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
            if max_bytes is not None:
                total = self.db.execute("SELECT COALESCE(SUM(size),0) AS n FROM evidence").fetchone()["n"]
                if total > max_bytes:
                    raise StoreError("the export would hold %d bytes of evidence (limit %d)" % (total, max_bytes), 413)
            manifest = {
                "evidence": [dict(row) for row in self.db.execute("SELECT * FROM evidence")],
                "jobs": [dict(row) for row in self.db.execute("SELECT id,evidence_id,status,ok,stage,error,created,started,finished FROM jobs")],
                "hypotheses": [dict(row) for row in self.db.execute("SELECT * FROM hypotheses")],
                "experiments": [dict(row) for row in self.db.execute("SELECT * FROM experiments")],
                "findings": [dict(row) for row in self.db.execute("SELECT * FROM findings")],
                "note": "Raw bytes are the blob files named by SHA-256. They are not embedded in the rows.",
            }
            with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("manifest.json", json.dumps(manifest, indent=1))
                for item in manifest["evidence"]:
                    archive.write(os.path.join(self.blob_dir, item["sha256"]), "blobs/" + item["sha256"])
            return destination
