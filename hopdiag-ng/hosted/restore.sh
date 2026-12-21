#!/bin/sh
# Restore a backup into an empty directory. Refuses to overwrite a live store.
# Usage: restore.sh ARCHIVE.tar DEST
set -eu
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
if [ ! -f "$2/lab.sqlite" ]; then
  echo "archive did not contain lab.sqlite. The destination may be incomplete." >&2
  exit 2
fi
echo "restored into $2"
