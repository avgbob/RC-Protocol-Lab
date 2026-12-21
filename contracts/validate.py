#!/usr/bin/env python3
"""Dependency-free validators for the shared contracts (contracts/schemas). Used by both agents' tests."""
import re

HEX64 = re.compile(r"[0-9a-f]{64}")
TRANSPORTS = {"sim", "replay", "web-serial", "native-serial", "usb-cdc-tool"}
CLASSES = {"fixture", "replay", "contributor", "preserved-simulator", "historical-bench", "bench"}
KINDS = {
    "hypothesis": ({"id", "kind", "statement", "status", "protocol_family", "created"},
                   ("status", {"proposed", "supported", "refuted", "inconclusive", "superseded"})),
    "experiment": ({"id", "kind", "definition_format", "definition_sha256", "status", "created"},
                   ("status", {"proposed-not-run", "approved", "run", "abandoned", "superseded"})),
    "finding": ({"id", "kind", "summary", "evidence", "verification", "created"},
                ("verification", {"unverified", "self-check", "independently-reproduced", "hardware-confirmed", "refuted"})),
    "evidence": ({"id", "kind", "capture_sha256", "manifest_format", "created"}, None),
}


def capture_manifest(m):
    """Return a list of problems (empty = valid)."""
    p = []
    for k in ("capture_sha256", "size", "filename", "transport", "evidence_class", "class_is_operator_label", "clocks", "commands_enabled"):
        if k not in m:
            p.append(f"missing {k}")
    if p:
        return p
    if not HEX64.fullmatch(str(m["capture_sha256"])): p.append("capture_sha256 is not 64 lowercase hex")
    if not isinstance(m["size"], int) or m["size"] < 1: p.append("size must be a positive integer")
    if "/" in m["filename"] or "\\" in m["filename"] or not m["filename"]: p.append("filename must be a single name")
    if m["transport"] not in TRANSPORTS: p.append(f"unknown transport {m['transport']}")
    if m["evidence_class"] not in CLASSES: p.append(f"unknown evidence_class {m['evidence_class']}")
    if m["class_is_operator_label"] is not True: p.append("class_is_operator_label must be true")
    if m["commands_enabled"] is not False: p.append("commands_enabled must be false")
    if not isinstance(m["clocks"], dict) or m["clocks"].get("firmware_timestamps_are_not_rf_timestamps") is not True:
        p.append("clocks must state firmware_timestamps_are_not_rf_timestamps")
    return p


def registry_record(r):
    kind = r.get("kind")
    if kind not in KINDS:
        return [f"unknown kind {kind}"]
    need, enum = KINDS[kind]
    p = [f"missing {k}" for k in sorted(need - set(r))]
    if enum and enum[0] in r and r[enum[0]] not in enum[1]:
        p.append(f"{enum[0]} {r[enum[0]]} not in {sorted(enum[1])}")
    if kind == "finding" and isinstance(r.get("evidence"), list):
        for e in r["evidence"]:
            if e.get("label") not in ("observed", "inferred", "assumed"):
                p.append("each finding.evidence item needs label observed|inferred|assumed")
    return p
