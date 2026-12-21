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


PROTOCOL_VERSION = "2024-11-05"
SCHEMA_VERSION = 1


def _tool(name, writes, description, properties, required=(), **flags):
    item = {
        "name": name,
        "description": description,
        "writes": writes,
        "serial": False,
        "schema_version": SCHEMA_VERSION,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": properties,
            "required": list(required),
        },
    }
    item.update(flags)
    return item


def tool_list():
    text = {"type": "string"}
    return [
        _tool("list_analyzers", False, "List hosted Python analyzers. No hardware.", {}),
        _tool("list_evidence", False, "List evidence rows this account may see.", {}),
        _tool("search_evidence", False, "Search visible evidence metadata. Does not read a model.", {"query": text}),
        _tool("get_evidence", False, "Read one evidence row.", {"evidence_id": text}, ("evidence_id",)),
        _tool("get_capture_manifest", False, "Read the stored capture manifest for one evidence id.", {"evidence_id": text}, ("evidence_id",)),
        _tool("get_job", False, "Read one analysis job.", {"job_id": text}, ("job_id",)),
        _tool("compare_results", False, "Compare two job records. Contributors are refused.", {"job_a": text, "job_b": text}, ("job_a", "job_b")),
        _tool("list_hypotheses", False, "List stored hypotheses.", {}),
        _tool("list_experiments", False, "List proposed experiments. None of them have been executed.", {}),
        _tool("list_findings", False, "List stored findings.", {}),
        _tool("research_progress", False, "Count visible evidence, jobs, hypotheses, and findings.", {}),
        _tool("evidence_report", False, "Build a markdown report from stored records. No model is called.", {"job_id": text}, ("job_id",)),
        _tool("protocol_documentation", False, "Static note that hosted commands are disabled. Not a live capture.", {}),
        _tool("analyze_evidence", True, "Queue analysis after the exact authorization sentence. Does not transmit.", {"evidence_id": text}, ("evidence_id",), requires_confirmation=True),
        _tool("record_hypothesis", True, "Store a hypothesis attributed to the authenticated account.", {"statement": text, "protocol_family": text, "described_as": text}, ("statement",)),
        _tool("propose_experiment", True, "Store an experiment definition. Does not run it.", {"name": text, "definition": {"type": "object"}, "hypothesis_id": text}, ("definition",), executes=False),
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
    if name == "list_experiments":
        return {"experiments": store.list_experiments(), "executed": False, "commands_enabled": False}
    if name == "protocol_documentation":
        return {
            "schema_version": SCHEMA_VERSION,
            "commands_enabled": False,
            "hardware_validated": False,
            "text": (
                "The hosted lab does not open a serial port, flash firmware, or transmit RF. "
                "Analysis requires the sentence: I authorize analysis of this capture. "
                "Original bytes are stored by SHA-256. Opening a USB port can assert DTR. "
                "The page refuses 1200 baud before requestPort. This note is not a live capture."
            ),
        }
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
    """JSON-RPC initialize, tools/list, and tools/call over the authenticated HTTP route.

    This is not a stdio session and it was not attached to OpenHands, Claude, or Codex.
    """
    method = str(body.get("method") or "")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": body.get("id"),
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "hosted-protocol-lab", "version": "phase3"},
                "commands_enabled": False,
                "schema_version": SCHEMA_VERSION,
            },
        }
    if method in ("notifications/initialized", "ping"):
        return {"jsonrpc": "2.0", "id": body.get("id"), "result": {}}
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": body.get("id"),
            "result": {"tools": tool_list(), "commands_enabled": False, "schema_version": SCHEMA_VERSION},
        }
    if method == "tools/call":
        params = body.get("params") or {}
        try:
            result = invoke(store, str(params.get("name") or ""), params.get("arguments") or {}, body.get("confirm"), actor)
        except StoreError as exc:
            return {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": exc.status, "message": str(exc)}}
        return {"jsonrpc": "2.0", "id": body.get("id"), "result": result}
    return {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": 404, "message": "unknown mcp method"}}
