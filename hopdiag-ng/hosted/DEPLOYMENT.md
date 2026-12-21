# Deployment

Target machine: Ubuntu with Docker Compose, Ryzen 9 9900X, 64 GB RAM, RTX 3060. The GPU is not used by this stack.

## What is implemented

- `Dockerfile` — `python:3.12.8-slim`, uid 10001, analyzers, the hosted package, `ui.html`, the one-trial fixture.
- `docker-compose.yml` — `api` (`--no-worker`), `worker`, volume `labdata`, health check, restart policy, loopback publish.
- `postgres` is profile `postgres` only. It loads `schema.postgres.sql` on first start. The default stack does not start it and the running code uses SQLite on the volume.
- `.env.example` and `deploy.sh`.

## What was verified

`deploy.sh` was run here. Docker was not installed, so it printed that no image was built and exited 0. No container was started. Do not describe this image as a running service until `docker compose up` has been executed on the server.

```sh
cp hopdiag-ng/hosted/.env.example hopdiag-ng/hosted/.env
# set HOSTED_TOKEN
sh hopdiag-ng/hosted/deploy.sh
# only after that succeeds and you intend to run it:
# docker compose --env-file .env up --build
```

Run that from `hopdiag-ng/hosted` after Docker exists. The script itself only parses compose when Docker and `.env` exist. It does not pass `--up`.

Azure: the same compose file can later move to a VM or to Container Apps. That move is not done. Check the nonprofit grant in the Azure portal before spending it. Do not assume Foundry or GPU quota is included. Do not change DNS until asked.
