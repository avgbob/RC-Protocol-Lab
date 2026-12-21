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

The API listens on `0.0.0.0` only inside the container. The published port is `127.0.0.1:8088`. Auth mode is `local`. `HOSTED_ALLOWED_HOSTS` defaults to `localhost`, `127.0.0.1`, and `::1`, which matches that published port and the in-container healthcheck. Do not add a public hostname until one is deliberately served. The container user is 10001, the root filesystem is read-only, capabilities are dropped, and the Docker socket is not mounted. Memory and CPU limits are set on the services. `/api/ready` is the healthcheck. The worker starts by recovering expired leases and keeps doing so while it runs.

Postgres is the Compose profile `postgres`. It is not in the default stack. Enabling it applies `schema.postgres.sql` on an empty volume. That was not done here. Do not point it at a live Supabase project without a separate decision.

## Backup, restore, rollback

```sh
sh backup.sh /var/lib/protocol-lab /var/backups/lab-$(date -u +%Y%m%dT%H%M%SZ).tar
sh restore.sh /var/backups/lab-STAMP.tar /var/lib/protocol-lab-restored
```

Restore will not overwrite a directory that already has `lab.sqlite`.

Rollback: `docker compose stop`, keep the previous image tag, and restore a backup into a new volume. Do not delete the only copy of `blobs/` before a restore has been checked with a SHA-256 of a known capture.

## Smoke

`python3 hopdiag-ng/hosted/tests/test_phase2.py` is the in-process smoke that was actually run. `.github/workflows/hosted-docker.yml` builds the image and curls `/api/ready` on a GitHub runner. It was not observed to run from this sandbox. A green workflow is still not a hardware test and not a public deploy.

`lab.strugglebussolutions.org` is not configured.
