# Storage contract

Raw evidence is a file named by the SHA-256 of the original bytes. Rows do not contain the capture.

A second submission of the same bytes does not replace the first row. It adds another evidence id with its own filename, transport, clocks, contributor, and owner. The blob file stays one file. If the new bytes differ under an existing hash, the write is rejected and nothing is replaced.

SQLite is the tested backend (`lab.sqlite`, WAL, `busy_timeout` 5s). Job claim uses `BEGIN IMMEDIATE` and updates only a row that is still `queued`. A running job has `lease_until`. `recover_abandoned` requeues an expired lease once (`recover_count`). The next expiry is `failed` / `abandoned`, which is not success.

Cancel sets `cancel_requested`. `finish` will not mark that job succeeded.

`read_blob` recomputes SHA-256. A mismatch is an error and export fails. Partial `*.tmp` files are deleted on open and are never treated as blobs. Blob writes use a unique temporary name and `fsync` before rename. `max_store_bytes` refuses a new blob that would exceed the cap.

`export_zip` refuses when the unique blob bytes, or the zip itself, exceed `max_bytes` (API: `HOSTED_EXPORT_MAX_BYTES`, default 512 MiB). The refusal is 413 and does not leave the temporary zip. An exception inside a job, including a missing blob, marks that job `failed` and does not stop the worker.

`backup.sh ROOT DEST.tar` takes an SQLite online backup, so the open WAL is folded into `lab.sqlite`, then copies each blob named by an evidence row and writes `manifest.json`. A symlink `lab.sqlite`, a symlink blob, a missing blob, or a hash mismatch fails the backup and does not produce the tar (the stage directory is removed). The snapshot is the committed rows at backup time. Blobs are copied after that. A commit that lands later is absent. In-flight `*.tmp` files are not included. This is not a single filesystem freeze of the data directory. A kill during the final `tar` can leave a partial archive; that archive will not pass restore verification.

`restore.sh ARCHIVE DEST` rejects absolute paths, `..`, symlinks, hard links, device nodes, and any member other than `lab.sqlite`, `manifest.json`, `blobs/`, and `blobs/<64 lowercase hex>`. It extracts into a staging directory, verifies integrity and blob hashes, and only then copies those files into `DEST`. `DEST` is refused, and not modified, when it already contains `lab.sqlite`, `manifest.json`, or `blobs`. Unrelated files in `DEST` are left in place. A failure before publication leaves `DEST` unchanged. An in-process error during publication removes only the files that restore created. `kill -9` during that copy can still leave a partial store; that case was not power-cycled. These scripts do not need Docker. They were run in this sandbox against a database that still had its WAL open, including hostile archives and a concurrent writer. PostgreSQL was not backed up.

Each claim stores `attempt_id`. Heartbeat, finish, failure, and recovery update a row only when that attempt still owns it.

PostgreSQL DDL is `schema.postgres.sql`. `pgstore.probe` connects with psycopg and, on failure, raises without opening SQLite. `pgstore.INSERT_EVIDENCE` has no `ON CONFLICT` merge. That SQL was not executed, because PostgreSQL could not be started here and no live Supabase project was contacted.

`schema.postgres.sql` now includes `jobs.attempt_id` and hypothesis author columns so the intended shape matches SQLite. That file was not executed. `pgstore.py` still only probes and defines an insert. Do not point `HOSTED_DATABASE_URL` at a production database until those methods have been run against a real server. The API process uses SQLite.
