#!/bin/sh
# Parse the compose file when Docker is installed.
# This script does not start containers and does not build an image.
set -eu
cd "$(dirname "$0")"
if ! command -v docker >/dev/null 2>&1; then
  echo "docker is not available. The compose file was not started and no image was built."
  exit 0
fi
if [ ! -f .env ]; then
  echo "Copy .env.example to .env and set HOSTED_TOKEN before configuring."
  exit 1
fi
docker compose --env-file .env config >/dev/null
echo "compose config parsed. Containers were not started."
