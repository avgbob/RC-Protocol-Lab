# Evidence storage

Raw bytes are files named by SHA-256 under `blobs/`. Database rows hold metadata only.

SQLite (`lab.sqlite`, WAL) is the store the tests run. It is also what `docker-compose.yml` mounts for `api` and `worker`.

`schema.postgres.sql` is the PostgreSQL form of the same tables: contributors, devices, firmware, evidence, sessions, jobs, hypotheses, experiments, findings. JSON becomes `jsonb`. Captures are still not embedded. That schema is valid to load into Supabase Postgres; no Supabase project was created and the schema was not applied here.

`GET /api/export` writes a zip with `manifest.json` and the blob files. Restoring the directory does not depend on Azure, Supabase, or any other host.

Evidence classes recorded as labels: `fixture`, `replay`, `contributor`, `preserved-simulator`, `historical-bench`. A label is not a verification.
