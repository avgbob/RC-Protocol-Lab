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
        {"name": "get_evidence", "writes": False, "serial": False},
        {"name": "get_job", "writes": False, "serial": False},
        {"name": "analyze_evidence", "writes": True, "serial": False, "requires_confirmation": True},
        {"name": "record_hypothesis", "writes": True, "serial": False},
        {"name": "propose_experiment", "writes": True, "serial": False, "executes": False},
    ]


def invoke(store, name, arguments, confirm):
    if name in FORBIDDEN or name not in {item["name"] for item in tool_list()}:
        raise StoreError("tool %r is not available. Serial, firmware, RF and shell tools are refused." % name, 403)
    arguments = arguments or {}
    if name == "list_analyzers":
        info = HA.compatibility()
        info["deployment"] = "hosted-python"
        info["hosted"] = True
        info["commands_enabled"] = False
        return info
    if name == "list_evidence":
        return {"evidence": store.list_evidence()}
    if name == "get_evidence":
        return store.get_evidence(str(arguments.get("evidence_id") or ""))
    if name == "get_job":
        return store.get_job(str(arguments.get("job_id") or ""))
    if name == "analyze_evidence":
        if confirm != HA.CONFIRM:
            raise StoreError("explicit authorization required. Type exactly: %s" % HA.CONFIRM)
        return {"job": store.enqueue(str(arguments.get("evidence_id") or "")), "commands_enabled": False}
    if name == "record_hypothesis":
        statement = str(arguments.get("statement") or "").strip()
        if not statement:
            raise StoreError("a hypothesis needs a statement")
        return store.add_hypothesis(statement, arguments.get("protocol_family"), arguments.get("contributor"))
    if name == "propose_experiment":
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
