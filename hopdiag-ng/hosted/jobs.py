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
        _execute(store, job_id, timeout_s)
    except Exception as exc:  # noqa: BLE001
        try:
            store.finish_error(job_id, "%s: %s. This is not a successful analysis." % (type(exc).__name__, exc))
        except Exception:
            return


def _execute(store, job_id, timeout_s):
    if store.cancel_requested(job_id):
        store.finish_error(job_id, "cancelled before the analyzer started", cancelled=True)
        return
    job = store.get_job(job_id)
    evidence = store.get_evidence(job["evidence_id"])
    try:
        content = store.read_blob(evidence["sha256"])
    except Exception as exc:  # noqa: BLE001
        store.finish_error(job_id, str(exc))
        return

    def cancel():
        store.heartbeat(job_id)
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
    if cancel():
        store.finish_error(job_id, "cancelled after the analyzer returned", cancelled=True)
        return
    store.finish(job_id, result)


def drain(store, timeout_s, limit=20):
    ran = 0
    while ran < limit:
        try:
            job_id = store.claim()
        except Exception:
            return ran
        if job_id is None:
            return ran
        run_job(store, job_id, timeout_s)
        ran += 1
    return ran


def loop(store, timeout_s, stop, idle_s=0.05, recover_s=30):
    last = 0.0
    while not stop():
        now = time.monotonic()
        if now - last >= recover_s:
            try:
                store.recover_abandoned()
            except Exception:
                pass
            last = now
        try:
            job_id = store.claim()
        except Exception:
            time.sleep(idle_s)
            continue
        if job_id is None:
            time.sleep(idle_s)
            continue
        run_job(store, job_id, timeout_s)
