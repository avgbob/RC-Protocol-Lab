"""Operator signals for the hosted lab.

Logs are one JSON object per line on stderr. They are not a metrics vendor
and they do not leave the machine unless the operator ships stderr.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time


_beats = {}
_beat_lock = threading.Lock()


def log_event(event, **fields):
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event}
    for key, value in fields.items():
        if key in ("password", "token", "secret", "authorization"):
            continue
        record[key] = value
    sys.stderr.write(json.dumps(record, default=str) + "\n")
    sys.stderr.flush()


def write_heartbeat(root, min_interval=5.0):
    """Replace worker-heartbeat.json at most once per interval."""
    now = time.monotonic()
    path = os.path.join(root, "worker-heartbeat.json")
    with _beat_lock:
        if now - _beats.get(path, 0.0) < min_interval:
            return False
        _beats[path] = now
    body = {
        "ok": True,
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pid": os.getpid(),
        "commands_enabled": False,
    }
    temporary = path + ".partial"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(body, handle)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    return True


def diagnostics(store):
    """Queue depth, quota, and the last backup status file. Admin callers only."""
    ops = store.operations()
    used = int(ops["used_bytes"])
    cap = int(ops["max_store_bytes"])
    warning = None
    if cap > 0 and used > int(cap * 0.8):
        warning = "store is above 80 percent of the configured byte cap"
    status_path = os.path.join(store.root, "backup-status.json")
    backup = None
    if os.path.isfile(status_path) and not os.path.islink(status_path):
        try:
            backup = json.loads(open(status_path, encoding="utf-8").read())
        except (OSError, json.JSONDecodeError):
            backup = {"ok": False, "error": "backup-status.json is not readable JSON"}
    heartbeat_path = os.path.join(store.root, "worker-heartbeat.json")
    heartbeat = None
    if os.path.isfile(heartbeat_path) and not os.path.islink(heartbeat_path):
        try:
            heartbeat = json.loads(open(heartbeat_path, encoding="utf-8").read())
        except (OSError, json.JSONDecodeError):
            heartbeat = {"ok": False, "error": "worker-heartbeat.json is not readable JSON"}
    return {
        "store": "sqlite",
        "jobs": ops["jobs"],
        "used_bytes": used,
        "max_store_bytes": cap,
        "capacity_warning": warning,
        "backup": backup,
        "worker_heartbeat": heartbeat,
        "commands_enabled": False,
        "note": "SQLite counters from this process. Not a Postgres or Supabase dashboard.",
    }
