# Supabase evaluation

No live Supabase project was contacted, created, or modified. No production URL, service key, or dashboard was used.

## What a local install keeps

The default store is SQLite (`lab.sqlite` plus blob files named by SHA-256). `server.py` exits 2 when `HOSTED_DATABASE_URL` is set. It does not open SQLite as a quiet substitute for that URL. Compose does not set the variable. The optional `docker-compose.postgres.yml` overlay starts a database container only when an operator asks for it, and the API process still uses SQLite.

## What was written for PostgreSQL

`pgstore.PostgresStore` applies `schema.postgres.sql`, stores metadata in PostgreSQL, and keeps blobs as files. Evidence inserts have no `ON CONFLICT`, so two submissions of the same hash stay two rows. Queue admission, claim (`FOR UPDATE SKIP LOCKED`), cancel, lease recovery, and the quota update run inside transactions with advisory locks. `export_portable` copies rows and blob files into the SQLite snapshot layout so `snapshot.verify` can check them. That copy is not `pg_basebackup` and not a Supabase backup.

A sandbox without a server skips `test_phase3_postgres.py`. `REQUIRE_POSTGRES=1` on the phase 3 Actions workflow fails closed if the disposable database is missing. The password in that workflow (`lab-ci-password`) exists only for the CI service. It is not a project secret.

## What Supabase would still require

Supporting Supabase later would mean a Postgres connection string (pooler, TLS, a role that is not the owner of every schema) plus object storage for the blob directory, keyed by the same SHA-256. Supabase Auth issues RS256 tokens from a project JWKS. The HS256 simulator in `identity.py` does not validate those tokens and must not be described as Supabase Auth. Row level security, `auth.users`, and storage buckets are not implemented. Do not point `HOSTED_DATABASE_URL` at a hosted project until the HTTP API actually uses `PostgresStore` for accounts, sessions, and audit, and until that path has been run against a disposable database rather than a production one.
