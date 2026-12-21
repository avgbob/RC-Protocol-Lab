#!/bin/sh
# Copy the SQLite database and blob directory. Does not need Docker.
# Usage: backup.sh ROOT DEST.tar
set -eu
if [ "$#" -ne 2 ]; then
  echo "usage: backup.sh ROOT DEST.tar" >&2
  exit 2
fi
if [ ! -f "$1/lab.sqlite" ]; then
  echo "unsupported: no lab.sqlite in $1. Nothing was backed up." >&2
  exit 2
fi
tar -C "$1" -cf "$2" lab.sqlite blobs
echo "backed up $1 to $2"
