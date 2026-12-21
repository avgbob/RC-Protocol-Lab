#!/usr/bin/env python3
"""Behavioural reproduction of hosted defects P2-001, P2-002 and P2-004 on the PRE-correction phase 2 commit 6cbc70e,
written against THAT commit's own job API (claim() -> id; finish(job_id, result); heartbeat(job_id)), so that a failure
here is the defect and not an API mismatch. Grok's regression file (test_phase2_review.py) targets the corrected API.

    python3 repro_phase2_old_api.py <hopdiag-ng/hosted directory of the commit under test>
Prints REPRODUCED / NOT REPRODUCED per defect. Exit 0 always (a reproduction tool, not a gate)."""
import hashlib, os, sys, tempfile

HOSTED = os.path.abspath(sys.argv[1])
sys.path.insert(0, HOSTED); sys.path.insert(0, os.path.join(HOSTED, "..", "app"))
from store import Store, StoreError  # noqa: E402

out = {}


def ev(store, body):
    d = hashlib.sha256(body).hexdigest()
    return store.add_evidence(d, "a.lines", body, "replay", "contributor", {}, {}, "ada", "ada")


# P2-001: a cancel-requested running job whose lease expires is requeued and keeps the (single) queue slot
s = Store(tempfile.mkdtemp(prefix="p2-001-old-"), queue_limit=1, lease_s=30)
e = ev(s, b"cancel-me"); s.enqueue(e["id"]); jid = s.claim(); s.request_cancel(jid)
s.db.execute("UPDATE jobs SET lease_until='2000-01-01T00:00:00Z' WHERE id=?", (jid,)); s.db.commit()
s.recover_abandoned(); st = s.get_job(jid)["status"]
try:
    s.enqueue(e["id"]); slot = "free"
except StoreError as x:
    slot = f"blocked ({x})"
out["P2-001 cancelled abandoned job"] = (st != "cancelled" or slot != "free", f"status after recovery={st}; next enqueue {slot}")

# P2-002: after the lease expires and a second worker claims the job, the first (stale) worker's result is accepted
s = Store(tempfile.mkdtemp(prefix="p2-002-old-"), lease_s=30)
e = ev(s, b"attempt-bytes"); s.enqueue(e["id"]); jid = s.claim()
s.db.execute("UPDATE jobs SET lease_until='2000-01-01T00:00:00Z' WHERE id=?", (jid,)); s.db.commit()
s.recover_abandoned(); jid2 = s.claim()
s.finish(jid, {"ok": True, "report": "stale worker"})            # the first worker, whose lease was taken over
j = s.get_job(jid)
out["P2-002 stale worker result"] = (jid2 == jid and j["status"] == "succeeded" and "stale worker" in (j.get("result_json") or str(j)),
                                     f"second claim={'same job' if jid2 == jid else jid2}; status after the stale finish={j['status']}")

# P2-004 (storage enforcement): the server ignores HOSTED_MAX_STORE_BYTES (serve() has no queue/store env plumbing)
import inspect, server  # noqa: E402
src = inspect.getsource(server)
out["P2-004 HOSTED_MAX_STORE_BYTES"] = ("HOSTED_MAX_STORE_BYTES" not in src,
                                        "server.py mentions HOSTED_MAX_STORE_BYTES" if "HOSTED_MAX_STORE_BYTES" in src else "server.py never reads HOSTED_MAX_STORE_BYTES")
for k, (rep, d) in out.items():
    print(("REPRODUCED     " if rep else "NOT REPRODUCED ") + k + ": " + d)
