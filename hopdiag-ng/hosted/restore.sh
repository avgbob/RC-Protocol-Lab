#!/bin/sh
# Restore a verified snapshot into an empty directory. Refuses to overwrite a live store.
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
if [ -e "$2/lab.sqlite" ]; then
  echo "refusing to overwrite $2/lab.sqlite. Nothing was restored." >&2
  exit 2
fi
mkdir -p "$2"
tar -C "$2" -xf "$1"
if ! python3 "$HERE/snapshot.py" verify "$2"; then
  rm -f "$2/lab.sqlite" "$2/lab.sqlite-wal" "$2/lab.sqlite-shm" "$2/manifest.json"
  rm -rf "$2/blobs"
  echo "restored database failed verification. Nothing was restored." >&2
  exit 2
fi
echo "restored into $2"
