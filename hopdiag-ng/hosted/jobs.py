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


class LostAttempt(Exception):
    """This worker no longer owns the job. Do not write a result."""


def run_job(store, job_id, timeout_s, attempt_id):
    try:
        _execute(store, job_id, timeout_s, attempt_id)
    except LostAttempt:
        return
    except Exception as exc:  # noqa: BLE001
        try:
            store.finish_error(
                job_id,
                "%s: %s. This is not a successful analysis." % (type(exc).__name__, exc),
                attempt_id=attempt_id,
            )
        except Exception:
            return


def _execute(store, job_id, timeout_s, attempt_id):
    if not store.heartbeat(job_id, attempt_id):
        return
    if store.cancel_requested(job_id):
        store.finish_error(job_id, "cancelled before the analyzer started", cancelled=True, attempt_id=attempt_id)
        return
    job = store.get_job(job_id)
    if job.get("attempt_id") != attempt_id:
        return
    evidence = store.get_evidence(job["evidence_id"])
    try:
        content = store.read_blob(evidence["sha256"])
    except Exception as exc:  # noqa: BLE001
        store.finish_error(job_id, str(exc), attempt_id=attempt_id)
        return

    def cancel():
        if not store.heartbeat(job_id, attempt_id):
            raise LostAttempt()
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
        store.finish_error(job_id, str(exc), cancelled=exc.status == 499, attempt_id=attempt_id)
        return
    if not store.heartbeat(job_id, attempt_id):
        return
    if store.cancel_requested(job_id):
        store.finish_error(job_id, "cancelled after the analyzer returned", cancelled=True, attempt_id=attempt_id)
        return
    store.finish(job_id, result, attempt_id)


def _take(store):
    claimed = store.claim()
    if not claimed:
        return None
    return claimed


def drain(store, timeout_s, limit=20):
    ran = 0
    while ran < limit:
        try:
            claimed = _take(store)
        except Exception:
            return ran
        if claimed is None:
            return ran
        job_id, attempt_id = claimed
        run_job(store, job_id, timeout_s, attempt_id)
        ran += 1
    return ran


def loop(store, timeout_s, stop, idle_s=0.05, recover_s=30, on_idle=None):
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
            claimed = _take(store)
        except Exception:
            time.sleep(idle_s)
            continue
        if claimed is None:
            if on_idle is not None:
                try:
                    on_idle()
                except Exception:
                    pass
            time.sleep(idle_s)
            continue
        job_id, attempt_id = claimed
        run_job(store, job_id, timeout_s, attempt_id)
