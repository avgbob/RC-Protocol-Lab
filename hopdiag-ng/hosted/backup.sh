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
python3 "$HERE/snapshot.py" pack "$stage" "$2"
python3 - "$1" "$2" <<'PY'
import json, os, sys, time
root, archive = sys.argv[1], sys.argv[2]
path = os.path.join(root, "backup-status.json")
temporary = path + ".partial"
body = {
    "ok": True,
    "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "archive": os.path.abspath(archive),
    "note": "snapshot.py verified the stage and pack renamed the archive. This is not a power-loss proof.",
}
with open(temporary, "w", encoding="utf-8") as handle:
    json.dump(body, handle)
    handle.write("\n")
    handle.flush()
    os.fsync(handle.fileno())
os.replace(temporary, path)
PY
echo "backed up $1 to $2"
