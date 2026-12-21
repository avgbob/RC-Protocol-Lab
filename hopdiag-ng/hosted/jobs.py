"""Background analysis. Runs the existing hopdiag analyzers. Sends no commands."""

from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.path.join(HERE, "..", "app"))
if APP not in sys.path:
    sys.path.insert(0, APP)

import hopdiag_log_analyze as HA  # noqa: E402


def run_job(store, job_id, timeout_s):
    try:
        _run_job(store, job_id, timeout_s)
    except Exception as exc:  # noqa: BLE001  e.g. the blob is missing: fail the job, keep the worker alive
        store.finish_error(job_id, "%s: %s" % (type(exc).__name__, exc))


def _run_job(store, job_id, timeout_s):
    if store.cancel_requested(job_id):
        store.finish_error(job_id, "cancelled before the analyzer started", cancelled=True)
        return
    job = store.get_job(job_id)
    evidence = store.get_evidence(job["evidence_id"])
    content = store.read_blob(evidence["sha256"])

    def cancel():
        return store.cancel_requested(job_id)

    try:
        result = HA.analyze_capture(
            content,
            HA.CONFIRM,
            evidence["filename"],
            preserve_dir=None,
            timeout_s=timeout_s,
            cancel=cancel,
            deployment="hosted-python",
        )
    except HA.AnalyzeError as exc:
        store.finish_error(job_id, str(exc), cancelled=exc.status == 499)
        return
    except Exception as exc:  # noqa: BLE001  any other failure ends this job, never the worker
        store.finish_error(job_id, "%s: %s" % (type(exc).__name__, exc))
        return
    if cancel():
        store.finish_error(job_id, "cancelled after the analyzer returned", cancelled=True)
        return
    store.finish(job_id, result)


def drain(store, timeout_s, limit=20):
    ran = 0
    while ran < limit:
        job_id = store.claim()
        if job_id is None:
            return ran
        run_job(store, job_id, timeout_s)
        ran += 1
    return ran


def loop(store, timeout_s, stop, idle_s=0.05, recover_every_s=30.0):
    # a job still 'running' after twice the analyzer timeout belongs to a worker that is gone
    store.recover_stale(2 * timeout_s)
    last = time.monotonic()
    while not stop():
        if time.monotonic() - last > recover_every_s:
            store.recover_stale(2 * timeout_s); last = time.monotonic()
        job_id = store.claim()
        if job_id is None:
            time.sleep(idle_s)
            continue
        run_job(store, job_id, timeout_s)
