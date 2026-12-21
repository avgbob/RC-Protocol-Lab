#!/bin/sh
# Restore a verified snapshot. Hostile tar members are rejected.
# The destination is not modified until the staged copy verifies.
# Usage: restore.sh ARCHIVE.tar DEST
set -eu
HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
if [ "$#" -ne 2 ]; then
  echo "usage: restore.sh ARCHIVE.tar DEST" >&2
  exit 2
fi
if [ ! -f "$1" ]; then
  echo "unsupported: archive $1 is missing. Nothing was restored." >&2
  exit 2
fi
exec python3 "$HERE/snapshot.py" restore "$1" "$2"
