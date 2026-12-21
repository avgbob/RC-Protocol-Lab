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

PostgreSQL DDL is `schema.postgres.sql`. `pgstore.probe` and `PostgresStore` raise `PostgresUnavailable` without creating `lab.sqlite` when the server cannot be reached. `INSERT_EVIDENCE` has no `ON CONFLICT`. The HTTP API does not construct `PostgresStore`. If `HOSTED_DATABASE_URL` is set, `server.py` exits before listen and does not open SQLite instead. `PostgresStore.export_portable` copies rows into a SQLite tree for `snapshot.verify`. It is not `pg_basebackup` and it was not pointed at Supabase. Execution against a server is the phase 3 Actions postgres job, not a local claim. See `SUPABASE_EVALUATION.md`.

Queue admission and the quota update use `BEGIN IMMEDIATE` on SQLite. A late cancel updates only `queued` or `running` rows. `finish` requires `status='running'`, `cancel_requested=0`, and the current `attempt_id`. `recover_abandoned` commits its read before any test barrier and updates a row only when that attempt's lease is still expired. Unreferenced blob files and `*.tmp` files are removed on the next `Store()` open. That sweep is not a substitute for a power-loss test.

`backup.sh` writes the archive to `DEST.partial` and renames it into place, then writes `backup-status.json` in the store root. A new restore destination is published by rename of a verified tree. `snapshot.py recover` promotes a leftover `.partial` directory after verification, or deletes it when verification fails. Member count and total bytes are bounded (defaults 100000 members and 8 GiB). Hashes are streamed. `manifest_version` must be 1. `kill -9` in those tests stops the process. It does not remove power.
