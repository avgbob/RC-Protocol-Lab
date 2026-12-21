"""Deterministic tools for a future research agent.

No tool opens a serial port, writes firmware, transmits, or skips the
operator's authorization sentence. Model providers are not called.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
for path in (os.path.join(ROOT, "hopdiag-ng", "app"), os.path.join(ROOT, "hopdiag-ng", "host", "irx4"), os.path.join(ROOT, "hopdiag-ng", "host", "capture_ng")):
    if path not in sys.path:
        sys.path.insert(0, path)

import hopdiag_log_analyze as HA  # noqa: E402
from experiment_plan import validate as validate_experiment  # noqa: E402
from link import CommandRejected, check_command  # noqa: E402

from store import StoreError  # noqa: E402

FORBIDDEN = {
    "open_serial", "serial_open", "write_serial", "firmware_flash", "flash",
    "rf_start", "start_rf", "transmit", "shell", "exec",
}


def tool_list():
    return [
        {"name": "list_analyzers", "writes": False, "serial": False},
        {"name": "list_evidence", "writes": False, "serial": False},
        {"name": "search_evidence", "writes": False, "serial": False},
        {"name": "get_evidence", "writes": False, "serial": False},
        {"name": "get_capture_manifest", "writes": False, "serial": False},
        {"name": "get_job", "writes": False, "serial": False},
        {"name": "compare_results", "writes": False, "serial": False},
        {"name": "list_hypotheses", "writes": False, "serial": False},
        {"name": "list_findings", "writes": False, "serial": False},
        {"name": "research_progress", "writes": False, "serial": False},
        {"name": "evidence_report", "writes": False, "serial": False},
        {"name": "analyze_evidence", "writes": True, "serial": False, "requires_confirmation": True},
        {"name": "record_hypothesis", "writes": True, "serial": False},
        {"name": "propose_experiment", "writes": True, "serial": False, "executes": False},
    ]


def _research_writer(role):
    if role not in ("admin", "researcher"):
        raise StoreError("this account cannot record hypotheses or experiments", 403)


def _actor_role(actor):
    if not actor:
        return "admin", None
    return actor.get("role") or "contributor", actor.get("id")


def _visible_rows(store, actor):
    role, owner = _actor_role(actor)
    if role == "contributor":
        return store.list_evidence(owner)
    return store.list_evidence()


def _own(store, actor, evidence_id):
    item = store.get_evidence(evidence_id)
    role, owner = _actor_role(actor)
    if role == "contributor" and item.get("owner_id") != owner:
        raise StoreError("unknown evidence", 404)
    return item


def invoke(store, name, arguments, confirm, actor=None):
    if name in FORBIDDEN or name not in {item["name"] for item in tool_list()}:
        raise StoreError("tool %r is not available. Serial, firmware, RF and shell tools are refused." % name, 403)
    arguments = arguments or {}
    role, owner = _actor_role(actor)
    if name == "list_analyzers":
        info = HA.compatibility()
        info["deployment"] = "hosted-python"
        info["hosted"] = True
        info["commands_enabled"] = False
        return info
    if name == "list_evidence":
        return {"evidence": _visible_rows(store, actor)}
    if name == "search_evidence":
        query = str(arguments.get("query") or "").lower()
        rows = []
        for item in _visible_rows(store, actor):
            blob = " ".join(str(item.get(key) or "") for key in ("filename", "sha256", "evidence_class", "transport", "contributor")).lower()
            if query in blob:
                rows.append(item)
        return {"evidence": rows, "commands_enabled": False}
    if name == "get_evidence":
        return _own(store, actor, str(arguments.get("evidence_id") or ""))
    if name == "get_capture_manifest":
        item = _own(store, actor, str(arguments.get("evidence_id") or ""))
        return {"id": item["id"], "sha256": item["sha256"], "manifest": item.get("manifest_json"), "commands_enabled": False}
    if name == "get_job":
        job = store.get_job(str(arguments.get("job_id") or ""))
        _own(store, actor, job["evidence_id"])
        return job
    if name == "compare_results":
        if role == "contributor":
            raise StoreError("a contributor account cannot compare other captures", 403)
        left = store.get_job(str(arguments.get("job_a") or ""))
        right = store.get_job(str(arguments.get("job_b") or ""))
        return {
            "job_a": left["id"],
            "job_b": right["id"],
            "status": [left["status"], right["status"]],
            "same_status": left["status"] == right["status"],
            "same_evidence": left["evidence_id"] == right["evidence_id"],
            "cross_check": [
                (left.get("result") or {}).get("crossCheck"),
                (right.get("result") or {}).get("crossCheck"),
            ],
            "commands_enabled": False,
        }
    if name == "list_hypotheses":
        return {"hypotheses": store.list_hypotheses()}
    if name == "list_findings":
        return {"findings": store.list_findings()}
    if name == "research_progress":
        evidence = _visible_rows(store, actor)
        jobs = store.list_jobs()
        if role == "contributor":
            allowed = {item["id"] for item in evidence}
            jobs = [job for job in jobs if job["evidence_id"] in allowed]
        counts = {}
        for job in jobs:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        return {
            "evidence": len(evidence),
            "jobs": counts,
            "hypotheses": len(store.list_hypotheses()),
            "findings": len(store.list_findings()),
            "commands_enabled": False,
            "hardware_validated": False,
        }
    if name == "evidence_report":
        job = store.get_job(str(arguments.get("job_id") or ""))
        item = _own(store, actor, job["evidence_id"])
        result = job.get("result") or {}
        lines = [
            "# Evidence report",
            "",
            "This report was built from stored records. No model was called.",
            "",
            "- Evidence: `%s`" % item["id"],
            "- SHA-256: `%s`" % item["sha256"],
            "- Filename: %s" % item["filename"],
            "- Class label (operator, not a verification): %s" % item["evidence_class"],
            "- Job: `%s` status `%s`" % (job["id"], job["status"]),
            "- Analyzer ok: %s" % result.get("ok"),
            "- Cross-check: %s" % (result.get("crossCheck") or job.get("error") or "none"),
            "",
            "A failed or cancelled job is not a successful analysis.",
            "No serial, firmware or RF command was sent.",
        ]
        return {"markdown": "\n".join(lines), "commands_enabled": False, "model_called": False}
    if name == "analyze_evidence":
        if confirm != HA.CONFIRM:
            raise StoreError("explicit authorization required. Type exactly: %s" % HA.CONFIRM)
        _own(store, actor, str(arguments.get("evidence_id") or ""))
        return {"job": store.enqueue(str(arguments.get("evidence_id") or "")), "commands_enabled": False}
    if name == "record_hypothesis":
        _research_writer(role)
        statement = str(arguments.get("statement") or "").strip()
        if not statement:
            raise StoreError("a hypothesis needs a statement")
        described = arguments.get("described_as", arguments.get("contributor"))
        if described is not None:
            described = str(described)
        return store.add_hypothesis(
            statement,
            arguments.get("protocol_family"),
            author_id=owner,
            author_username=(actor or {}).get("username"),
            described_as=described,
        )
    if name == "propose_experiment":
        _research_writer(role)
        definition = arguments.get("definition")
        if not isinstance(definition, dict):
            raise StoreError("definition must be an object")
        try:
            validate_experiment(definition, check_command)
        except (ValueError, CommandRejected) as exc:
            raise StoreError("experiment was not stored: %s" % exc) from exc
        saved = store.add_experiment(str(arguments.get("name") or "untitled"), definition, arguments.get("hypothesis_id"))
        saved["executed"] = False
        saved["commands_sent"] = 0
        return saved
    raise StoreError("unknown tool", 404)


def mcp(store, body, actor):
    """A small tools/list and tools/call shape. Not a network call to a model."""
    method = str(body.get("method") or "")
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": body.get("id"), "result": {"tools": tool_list(), "commands_enabled": False}}
    if method == "tools/call":
        params = body.get("params") or {}
        try:
            result = invoke(store, str(params.get("name") or ""), params.get("arguments") or {}, body.get("confirm"), actor)
        except StoreError as exc:
            return {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": exc.status, "message": str(exc)}}
        return {"jsonrpc": "2.0", "id": body.get("id"), "result": result}
    return {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": 404, "message": "unknown mcp method"}}
