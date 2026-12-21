# Storage contract

Raw evidence is a file named by the SHA-256 of the original bytes. Rows do not contain the capture.

A second submission of the same bytes does not replace the first row. It adds another evidence id with its own filename, transport, clocks, contributor, and owner. The blob file stays one file. If the new bytes differ under an existing hash, the write is rejected and nothing is replaced.

SQLite is the tested backend (`lab.sqlite`, WAL, `busy_timeout` 5s). Job claim uses `BEGIN IMMEDIATE` and updates only a row that is still `queued`. A running job has `lease_until`. `recover_abandoned` requeues an expired lease once (`recover_count`). The next expiry is `failed` / `abandoned`, which is not success.

Cancel sets `cancel_requested`. `finish` will not mark that job succeeded.

`read_blob` recomputes SHA-256. A mismatch is an error and export fails. Partial `*.tmp` files are deleted on open and are never treated as blobs. Blob writes use a unique temporary name and `fsync` before rename. `max_store_bytes` refuses a new blob that would exceed the cap.

`export_zip` refuses when the unique blob bytes, or the zip itself, exceed `max_bytes` (API: `HOSTED_EXPORT_MAX_BYTES`, default 512 MiB). The refusal is 413 and does not leave the temporary zip. An exception inside a job, including a missing blob, marks that job `failed` and does not stop the worker.

`backup.sh ROOT DEST.tar` and `restore.sh ARCHIVE DEST` copy `lab.sqlite` and `blobs/`. Restore refuses to overwrite an existing `lab.sqlite`. These scripts do not need Docker. They were run in this sandbox.

PostgreSQL DDL is `schema.postgres.sql`. `pgstore.probe` connects with psycopg and, on failure, raises without opening SQLite. `pgstore.INSERT_EVIDENCE` has no `ON CONFLICT` merge. That SQL was not executed, because PostgreSQL could not be started here and no live Supabase project was contacted.

Do not point `HOSTED_DATABASE_URL` at a production database until the Postgres methods have been run against a real server. The API process uses SQLite unless that work is finished.
