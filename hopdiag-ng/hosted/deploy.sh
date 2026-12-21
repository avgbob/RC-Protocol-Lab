#!/bin/sh
# Install the hosted lab with Docker Compose, or say clearly that it did not.
# Loopback publish only. Does not change DNS and does not start a GPU service.
set -eu
cd "$(dirname "$0")"
if ! command -v docker >/dev/null 2>&1; then
  echo "unsupported: docker is not available. Nothing was built and nothing was started."
  exit 2
fi
if [ ! -f .env ]; then
  echo "unsupported: copy .env.example to .env and set HOSTED_BOOTSTRAP_PASSWORD. Nothing was built and nothing was started."
  exit 2
fi
docker compose --env-file .env config >/dev/null
echo "compose config parsed."
if [ "${1:-}" != "--up" ]; then
  echo "refusing to start containers without --up. Nothing was started."
  exit 2
fi
docker compose --env-file .env up -d --build
echo "compose up was requested. Confirm /api/ready before calling this a deployment."
