#!/bin/sh
set -eu
ROOT=$(git rev-parse --show-toplevel)
OLD=a9ab0480bb17d89a2c90b56412cd2cff3cfbcc18
BASE=e676804
printf 'base=%s old=%s\n' "$BASE" "$OLD"
for key in deploybadge 'data-nav="acquire"' 'Apply state:'; do
  if git show "$OLD":hopdiag-ng/app/ui.html | grep -Fq "$key"; then echo "present: $key"; else echo "missing: $key"; fi
done
if git show "$OLD":hopdiag-ng/hosted/server.py | grep -Fq 'path.startswith("/ux/")'; then echo 'ux route present'; else echo 'ux route missing'; fi
git -C "$ROOT" show "$OLD":hopdiag-ng/hosted/docker-compose.yml | grep -n 'POSTGRES_PASSWORD' || true
