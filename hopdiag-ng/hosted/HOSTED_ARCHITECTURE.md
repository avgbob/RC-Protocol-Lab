# Hosted architecture

Branch: `grok/hosted-protocol-lab`. This is not `main` and it is not merged.

The hosted lab is the same `hopdiag-ng/app/ui.html` served by `hopdiag-ng/hosted/server.py`. The localhost application remains `hopdiag-ng/app/hdng_app.py`. It was not replaced.

```text
browser (Chrome/Edge)
  Web Serial, replay, or simulated instrument  — read only, bytes stay in the browser
  explicit authorization
        |
        v
hosted API  127.0.0.1 by default
  original bytes stored by SHA-256
  job queue
        |
        v
worker process
  existing f35hd_analyze.py / f35sr_analyze.py
  no serial port, no firmware command
        |
        v
same page shows the report
```

The verified store is SQLite plus files. `schema.postgres.sql` is the same model for PostgreSQL and Supabase Postgres. It was not applied to a running database here.

The initial deployment target is the existing Ubuntu machine (Docker Compose, loopback port). The same compose file is the portable unit for a later Azure VM or Container Apps deployment. Nothing was provisioned. `lab.strugglebussolutions.org` was not configured.

Microsoft nonprofit Azure credits, Foundry, and Azure-hosted models were not assumed to be available and were not called. GPU is not required for ordinary analysis.

Docker was not installed in the environment that produced this branch. The Dockerfile and compose file are implemented and unbuilt. See `TEST_RESULTS.md`.
