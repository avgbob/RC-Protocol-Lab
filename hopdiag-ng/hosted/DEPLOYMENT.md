# Deployment

Target hardware, when the operator chooses to install it: Ubuntu, Ryzen 9 9900X, 64 GB RAM, RTX 3060. Ordinary analysis does not request the GPU. This repository does not change that machine, DNS, or a cloud bill.

## Install

On a machine that has Docker Compose:

```sh
cd hopdiag-ng/hosted
cp .env.example .env
# set HOSTED_BOOTSTRAP_PASSWORD
sh deploy.sh          # parses config, does not start containers, exits 2
sh deploy.sh --up     # build and start, loopback port 127.0.0.1:8088
```

If `docker` is missing, `deploy.sh` prints `unsupported: docker is not available. Nothing was built and nothing was started.` and exits 2. That is the result in this sandbox.

The image uses `CMD`, not `ENTRYPOINT`. Compose replaces that command: the API process is `server.py --no-worker` and the worker process is `worker.py`. The API does not run the analyzer. The worker does. The worker healthcheck is disabled so it does not inherit the API probe. The image creates `/var/lib/protocol-lab` owned by uid 10001 so a fresh named volume is writable by that user. The API listens on `0.0.0.0` only inside the container. The published port is `127.0.0.1:8088` unless `HOSTED_PUBLISH_PORT` is set. Auth mode is `local`. `HOSTED_ALLOWED_HOSTS` defaults to `localhost`, `127.0.0.1`, and `::1`. Do not add a public hostname until one is deliberately served. The container user is 10001, the root filesystem is read-only, capabilities are dropped, and the Docker socket is not mounted. Memory and CPU limits are set on the services. `/api/ready` is the API healthcheck.

`HOSTED_MAX_STORE_BYTES` is the same setting on the API and the worker. The Compose default is `536870912` (512 MiB), matching `.env.example`. Setting the variable changes admission. It is not hardcoded.

PostgreSQL is not in `docker-compose.yml`. Compose interpolates every service in a file, including a profile that is not selected, which is why `POSTGRES_PASSWORD` used to fail a SQLite-only `up` (Actions run 50862325413, job 156987157518). The database is now `docker-compose.postgres.yml`. That file still has no default password:

```sh
docker compose -f docker-compose.yml -f docker-compose.postgres.yml --profile postgres --env-file .env up -d
```

`HOSTED_DATABASE_URL` is not a switch that turns the API onto PostgreSQL. Setting it makes `server.py` exit 2 with the statement that SQLite was not started as a substitute. Leave it unset for the default Compose file. The postgres overlay still requires `POSTGRES_PASSWORD` with no empty default, and it still does not set `HOSTED_DATABASE_URL` on the API. `deploy.sh` does not add that overlay and does not pass `--profile postgres`. Do not point it at a live Supabase project.

`backup.sh` leaves `backup-status.json` next to `lab.sqlite` after a pack that followed a verified snapshot. `worker.py` writes `worker-heartbeat.json` in `HOSTED_ROOT`. An administrator can read both through `GET /api/admin/diagnostics`. Recovery of an interrupted new-destination restore is `python3 snapshot.py recover DEST`, which promotes a verified `DEST.partial` or deletes a bad one. That is process-crash recovery of the publish step, not a power-loss guarantee.

Do not publish the service. The published port stays on loopback. Do not add a public host to `HOSTED_ALLOWED_HOSTS` in this tree.

## Backup, restore, rollback

```sh
sh backup.sh /var/lib/protocol-lab /var/backups/lab-$(date -u +%Y%m%dT%H%M%SZ).tar
sh restore.sh /var/backups/lab-STAMP.tar /var/lib/protocol-lab-restored
```

Restore will not overwrite a directory that already has `lab.sqlite`, `manifest.json`, or `blobs`. Other files in that directory are left alone. See `STORAGE_CONTRACT.md` for what the snapshot does and does not freeze.

Rollback: `docker compose stop`, keep the previous image tag, and restore a backup into a new volume. Do not delete the only copy of `blobs/` before a restore has been checked with a SHA-256 of a known capture.

## Smoke

`python3 hopdiag-ng/hosted/tests/test_phase2.py`, `test_phase2_review.py`, and `test_phase2_review2.py` are the in-process checks that were actually run. `.github/workflows/hosted-docker.yml` builds the image and, in a second job, runs `compose-smoke.sh` (login, evidence, queued analysis, cancel, worker recovery, API restart, backup/restore). The smoke script uses its own Compose project name and a temporary env file. It does not write `.env` and its `down -v` does not remove another project's volumes. GitHub Actions run 50862325413 failed in the Compose job before any container started, because the unused PostgreSQL service required `POSTGRES_PASSWORD`. Run [50866508575](https://github.com/avgbob/RC-Protocol-Lab/actions/runs/50866508575) on `24effad` passed both the smoke job and Compose job `157001879948` (`compose smoke passed`, project `protocol-lab-smoke-2115`). Docker is not installed in this sandbox, so that script was not executed here. A green workflow is not a hardware test or a public deploy.

`lab.strugglebussolutions.org` is not configured.
