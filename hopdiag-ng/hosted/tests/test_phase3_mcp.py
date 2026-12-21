#!/usr/bin/env python3
"""Local MCP handshake. No OpenHands, Claude, or Codex client was connected."""

import json
import os
import sys
import tempfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTED = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HOSTED)

import agent  # noqa: E402
import server  # noqa: E402
from store import Store, StoreError  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def call(port, method, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, "/api/mcp"),
        data=data,
        headers={"Content-Type": "application/json", "X-HDNG-Token": "mcp-token"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return res.status, json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def main():
    root = tempfile.mkdtemp(prefix="phase3-mcp-")
    store = Store(root)
    try:
        agent.invoke(store, "record_hypothesis", {"statement": "not stored"}, None, {"id": "c", "role": "contributor", "username": "c"})
        check(False, "a contributor cannot record a hypothesis")
    except StoreError as exc:
        check(exc.status == 403, "a contributor cannot record a hypothesis")
    try:
        agent.invoke(store, "propose_experiment", {"definition": {}}, None, {"id": "c", "role": "contributor", "username": "c"})
        check(False, "a contributor cannot propose an experiment")
    except StoreError as exc:
        check(exc.status == 403, "a contributor cannot propose an experiment")
    note = agent.invoke(store, "protocol_documentation", {}, None, {"id": "a", "role": "researcher", "username": "a"})
    check(note["commands_enabled"] is False and "transmit RF" in note["text"], "protocol documentation says commands are disabled")
    listed = agent.invoke(store, "list_experiments", {}, None, {"id": "a", "role": "researcher", "username": "a"})
    check(listed["experiments"] == [] and listed["executed"] is False, "listing experiments does not run one")
    httpd = server.serve(root, "mcp-token", port=0, with_worker=False, auth_mode="token")
    port = httpd.server_address[1]
    try:
        status, init = call(port, "POST", {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        result = init.get("result") or {}
        check(status == 200 and result.get("protocolVersion") == "2024-11-05" and result.get("commands_enabled") is False,
              "initialize returns the protocol version and no commands")
        status, tools = call(port, "POST", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        rows = (tools.get("result") or {}).get("tools") or []
        names = {item["name"] for item in rows}
        check(status == 200 and rows and all(item["serial"] is False and "inputSchema" in item for item in rows),
              "tools/list is read-only shaped and not serial")
        check("delete_evidence" not in names and "list_experiments" in names and "protocol_documentation" in names,
              "there is no delete-evidence tool")
        status, refused = call(port, "POST", {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "open_serial", "arguments": {}}})
        check(refused.get("error", {}).get("code") == 403, "tools/call still refuses a serial tool")
    finally:
        httpd.lab.close()
        httpd.shutdown()
    if fails:
        print("PHASE3 MCP FAILED")
        sys.exit(1)
    print("PHASE3 MCP PASSED")


if __name__ == "__main__":
    main()
