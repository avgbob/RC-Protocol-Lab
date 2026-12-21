#!/bin/sh
# Consistent online snapshot of lab.sqlite (including the WAL) and blobs.
# Usage: backup.sh ROOT DEST.tar
set -eu
HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
if [ "$#" -ne 2 ]; then
  echo "usage: backup.sh ROOT DEST.tar" >&2
  exit 2
fi
if [ ! -f "$1/lab.sqlite" ]; then
  echo "unsupported: no lab.sqlite in $1. Nothing was backed up." >&2
  exit 2
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 "$HERE/snapshot.py" backup "$1" "$stage"
tar -C "$stage" -cf "$2" lab.sqlite blobs manifest.json
echo "backed up $1 to $2"
