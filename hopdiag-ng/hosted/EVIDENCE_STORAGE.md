# Evidence storage

Raw bytes are files named by SHA-256 under `blobs/`. Database rows hold metadata only. Identical bytes are one file and many submission rows. See `STORAGE_CONTRACT.md`.

SQLite (`lab.sqlite`, WAL, busy timeout) is the store the tests ran. It is also what `docker-compose.yml` mounts for `api` and `worker`.

`schema.postgres.sql` is the PostgreSQL form, including `blobs` separate from `evidence`. It was not applied to a server and not to Supabase.

`GET /api/export` writes a zip with `manifest.json` and the blob files. Restoring the directory does not depend on Azure, Supabase, or any other host.

Evidence classes recorded as labels: `fixture`, `replay`, `contributor`, `preserved-simulator`, `historical-bench`. A label is not a verification.
