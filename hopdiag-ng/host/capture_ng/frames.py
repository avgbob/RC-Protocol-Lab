"""Classify CRC-validated XN297 frames before channel and hop scoring.

The class is based on decoded address and payload, never on RF channel or
short-frame count. Direction of a reply is inferred from its timing, not
established by this classifier.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "xn297probe"))
import xn297_py  # noqa: E402

BIND_ADDRESS = "c7953cbba5"


def classify(addr, payload, operational_address=None):
    """Return a conservative frame class for a validated address/payload."""
    addr = (addr or "").lower()
    payload = bytes(payload)
    if addr == BIND_ADDRESS:
        if len(payload) == 8 and payload[0] == 0xa0:
            return "bind_a0"
        if len(payload) == 8 and payload[0] == 0xa1:
            return "bind_a1"
        if not payload:
            return "bind_ack_empty"
        if len(payload) == 6 and payload[0] in (0x50, 0x51):
            return "confirmation_%02x" % payload[0]
        return "bind_other"
    if operational_address and addr == operational_address.lower():
        if len(payload) == 9:
            return "control_candidate"
        if len(payload) <= 1:
            return "operational_reply_short"
        return "operational_other"
    return "other_identity"


def decode_line(line, operational_address=None):
    """Decode one @raw line. Invalid or ambiguous decodes stay as raw evidence."""
    words = line.split()
    out = {"raw": line, "class": "unknown", "observed": True}
    if len(words) < 4 or words[0] != "@raw":
        return out
    try:
        out.update(t_us=int(words[1]), ch=int(words[2]))
        raw = bytes.fromhex(words[3])
    except ValueError:
        out["class"] = "malformed"
        return out
    decoded = list(xn297_py.probe(raw, max_out=4))
    if len(decoded) != 1:
        out["class"] = "ambiguous" if decoded else "invalid_crc_or_framing"
        return out
    d = decoded[0]
    payload = bytes.fromhex(d["payload"])
    out.update(address=d["addr"], payload=payload.hex(),
               **{"class": classify(d["addr"], payload, operational_address)})
    return out
