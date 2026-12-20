#!/usr/bin/env python3
"""Read-only IRX4 STM32F103CB application image preflight. Never writes or flashes.

Flag layout from local Multi4in1 STM32F1 1.3.1 tools/linux64/do_version.
This is a file-level compatibility assessment, not a radio acceptance oracle.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

APP_BASE = 0x08002000
APP_LIMIT = 0x08020000
RAM_BOTTOM, RAM_TOP = 0x20000000, 0x20005000
ORDERS = ("AETR", "AERT", "ARET", "ARTE", "ATRE", "ATER", "EATR", "EART", "ERAT", "ERTA", "ETRA", "ETAR",
          "TEAR", "TERA", "TREA", "TRAE", "TARE", "TAER", "RETA", "REAT", "RAET", "RATE", "RTAE", "RTEA")
SIGNATURE = re.compile(rb"multi-x([0-9a-fA-F]{8})-([0-9]{8})$")


def inspect(path):
    path = Path(path)
    data = path.read_bytes()
    match = SIGNATURE.search(data)
    body_size = match.start() if match else len(data)
    sp, reset = struct.unpack_from("<II", data) if len(data) >= 8 else (0, 0)
    findings = []
    if not (RAM_BOTTOM < sp <= RAM_TOP and sp % 8 == 0):
        findings.append("initial stack pointer outside aligned STM32F103CB SRAM")
    if not (reset & 1 and APP_BASE <= (reset & ~1) < APP_BASE + body_size <= APP_LIMIT):
        findings.append("reset vector incompatible with assumed bootloader_20 application range")
    if len(data) > APP_LIMIT - APP_BASE:
        findings.append("file exceeds application flash range")
    signature = None
    if match:
        flags = int(match[1], 16)
        order = (flags >> 2) & 31
        signature = {"text": match[0].decode(), "flags_hex": match[1].decode(), "version": match[2].decode(),
                     "module_type": flags & 3,
                     # 31 (11111) is what the board core's do_version writes when the source declares no channel order:
                     # a firmware without channel mapping (the receive-only capture firmware) declares none.
                     "channel_order": ORDERS[order] if order < len(ORDERS) else "not declared" if order == 31 else None,
                     "bootloader_support": bool(flags & (1 << 7)), "check_for_bootloader": bool(flags & (1 << 8)),
                     "invert_telemetry": bool(flags & (1 << 9)), "multi_status": bool(flags & (1 << 10)),
                     "multi_telemetry": bool(flags & (1 << 11)), "debug_serial": bool(flags & (1 << 12)),
                     "module_subtype": (flags >> 13) & 7, "reserved_bits": flags >> 16}
        if signature["module_type"] != 1 or signature["module_subtype"] != 0:
            findings.append("signature does not identify standard STM32F103CB")
        if signature["channel_order"] is None:
            findings.append("signature channel order unknown")
        if signature["version"] == "00000000":
            findings.append("signature has no MultiProtocol version")
        if not signature["bootloader_support"] or not signature["check_for_bootloader"]:
            findings.append("signature lacks bootloader-support or application bootloader-check marker")
    else:
        findings.append("no recognized MultiProtocol signature at end of image")
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "body_bytes": body_size, "body_sha256": hashlib.sha256(data[:body_size]).hexdigest(),
            "assumed_application_base": hex(APP_BASE), "initial_sp": hex(sp), "reset_vector": hex(reset),
            "signature": signature, "findings": findings, "hardware_validation": False, "flash_authorized": False}


def compare(candidate, reference):
    left, right = candidate["signature"], reference["signature"]
    keys = ("module_type", "module_subtype", "channel_order", "bootloader_support", "check_for_bootloader",
            "invert_telemetry", "multi_status", "multi_telemetry", "debug_serial", "version")
    differences = {key: {"candidate": left[key], "reference": right[key]} for key in keys if left and right and left[key] != right[key]}
    if bool(left) != bool(right):
        differences["signature_presence"] = {"candidate": left is not None, "reference": right is not None}
    return {"candidate": candidate, "reference": reference, "signature_differences": differences,
            "radio_menu_compatibility": "unverified", "flash_authorized": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--reference")
    args = parser.parse_args()
    report = inspect(args.image)
    if args.reference:
        report = compare(report, inspect(args.reference))
    print(json.dumps(report, indent=2))
