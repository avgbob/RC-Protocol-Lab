#!/usr/bin/env python3
"""Host side of `rc-lab-candidate/1` (milestone-e/CANDIDATE_SCHEMA.md): validation, derived view, wire encoding,
candidate hash and the EXPECTED effective-configuration digest.

Derivation comes from the independent reference (milestone-e/reference/sgf22_f35_reference.py), never from the
firmware, so a readback that matches is evidence and not a tautology. Error codes equal the firmware's VALIDATE codes."""
import copy, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reference"))
from sgf22_f35_reference import derive, ORDER_NAMES, HOP_TABLE, ORDERS, crc8  # noqa: E402

FORMAT = "rc-lab-candidate/1"
CUSTOM = 0xFE
OV = {"crc": 1, "row": 2, "order": 4, "hops": 8, "a0": 16}
FL = {"grid": 1, "listen": 2, "cold_a1": 4, "reconnect": 8}
HOP_MAX = 83
# The ten compiled presets (p51_configs[] of the reference firmware): id, a1, listen, grid, reconnect, cold
PRESETS = {
    0: ("080014", 14, 0, 0, 0, 0), 1: ("090013", 14, 0, 0, 0, 0), 2: ("090013", 28, 0, 0, 0, 0),
    3: ("090013", 28, 1, 0, 0, 0), 4: ("090013", 28, 1, 1, 0, 0), 5: ("41000F", 14, 0, 0, 0, 0),
    6: ("41000F", 28, 1, 1, 0, 0), 7: ("090013", 0, 0, 0, 1, 0), 8: ("080014", 0, 0, 0, 1, 0),
    9: ("080014", 14, 0, 0, 0, 1),
}


def fnv1a32(data):
    h = 2166136261
    for b in data:
        h ^= b; h = (h * 16777619) & 0xFFFFFFFF
    return h


def reference_candidate(n):
    id_, a1, lis, grid, rc, cold = PRESETS[n]
    return {"format": FORMAT, "candidate_id": f"ref-RX{n:02d}", "label": f"RX{n:02d} (compiled reference preset)",
            "protocol": "sgf22-f35", "aircraft_family": "P-51", "origin": {"kind": "reference", "preset": n},
            "immutable": True, "identity": {"id": id_, "a0": "55"},
            "overrides": {"crc": None, "row": None, "order": None, "hops": None},
            "bind": {"a1_count": a1, "grid": bool(grid), "listen": bool(lis), "cold_a1": bool(cold), "reconnect": bool(rc)}}


def duplicate(c, candidate_id, label=None):
    d = copy.deepcopy(c); d["immutable"] = False; d["candidate_id"] = candidate_id
    d["origin"] = {"kind": "duplicate", "of": c["candidate_id"]}; d["label"] = label or f"copy of {c['candidate_id']}"
    return d


def _hex(s, n):
    if not isinstance(s, str) or len(s) != 2 * n: return None
    try: return bytes.fromhex(s)
    except ValueError: return None


def validate(c):
    """Return a list of {code, field, message}. Empty = valid."""
    e = []
    add = lambda code, field, msg: e.append({"code": code, "field": field, "message": msg})
    if c.get("format") != FORMAT: add("SYNTAX", "format", f"format must be {FORMAT}")
    ident = c.get("identity") or {}; ov = c.get("overrides") or {}; b = c.get("bind") or {}
    if ident.get("id") in (None, ""): add("INVALID_NOID", "identity.id", "an identity (6 hex digits) is required")
    elif _hex(ident["id"], 3) is None: add("SYNTAX", "identity.id", "identity must be 6 hex digits")
    if _hex(ident.get("a0", "55"), 1) is None: add("SYNTAX", "identity.a0", "a0 must be 2 hex digits")
    if ov.get("crc") is not None and _hex(ov["crc"], 1) is None: add("SYNTAX", "overrides.crc", "crc must be 2 hex digits")
    if ov.get("row") is not None and ov["row"] not in range(5): add("PARAM_RANGE", "overrides.row", "row is 0-4")
    if ov.get("order") is not None and ov["order"] not in range(4): add("PARAM_RANGE", "overrides.order", "order is 0-3")
    if ov.get("hops") is not None:
        h = ov["hops"]
        if not isinstance(h, list) or len(h) != 4 or not all(isinstance(x, int) for x in h): add("SYNTAX", "overrides.hops", "four integers")
        elif any(x < 0 or x > HOP_MAX for x in h): add("PARAM_RANGE", "overrides.hops", f"channels 0-{HOP_MAX}")
        elif len(set(h)) != 4: add("INVALID_HOPS", "overrides.hops", "the four channels must differ")
    a1 = b.get("a1_count", 14)
    if not isinstance(a1, int) or not 0 <= a1 <= 40: add("PARAM_RANGE", "bind.a1_count", "a1_count is 0-40"); a1 = 14
    rc = bool(b.get("reconnect"))
    if (rc and a1 != 0) or (not rc and a1 == 0): add("INVALID_A1", "bind.a1_count", "a1_count must be 0 exactly when reconnect is set")
    if (b.get("listen") and b.get("cold_a1")) or (rc and (b.get("grid") or b.get("listen") or b.get("cold_a1"))):
        add("INVALID_COMBO", "bind", "listen excludes cold_a1; reconnect excludes grid, listen and cold_a1")
    return e


def encode(c):
    """The candidate as firmware fields (canonical: auto fields are 0, as the firmware stores them)."""
    ident, ov, b = c["identity"], c["overrides"], c["bind"]
    idb = bytes.fromhex(ident["id"]); a0 = int(ident.get("a0", "55"), 16)
    mask = (OV["a0"] if a0 != 0x55 else 0)
    crc = row = order = 0; hops = [0, 0, 0, 0]
    if ov.get("crc") is not None: mask |= OV["crc"]; crc = int(ov["crc"], 16)
    if ov.get("row") is not None: mask |= OV["row"]; row = ov["row"]
    if ov.get("order") is not None: mask |= OV["order"]; order = ov["order"]
    if ov.get("hops") is not None: mask |= OV["hops"]; hops = list(ov["hops"])
    fl = sum(v for k, v in FL.items() if b.get(k))
    return {"id": idb, "a0": a0, "ov": mask, "crc": crc, "row": row, "order": order, "hops": hops, "a1": b["a1_count"], "fl": fl}


def candidate_hash(c):
    f = encode(c)
    return fnv1a32(bytes([1, CUSTOM, *f["id"], f["a0"], f["ov"], f["crc"], f["row"], f["order"], *f["hops"], f["a1"], f["fl"]]))


def wire(c):
    """SET lines that build this candidate from nothing (every field explicit, so no default is relied on)."""
    f = encode(c); ov = c["overrides"]; b = c["bind"]
    lines = [f"SET id {f['id'].hex().upper()}", f"SET a0 {f['a0']:02X}"]
    lines.append("SET crc auto" if ov.get("crc") is None else f"SET crc {f['crc']:02X}")
    lines.append("SET row auto" if ov.get("row") is None else f"SET row {f['row']}")
    lines.append("SET ord auto" if ov.get("order") is None else f"SET ord {f['order']}")
    lines.append("SET hop auto" if ov.get("hops") is None else "SET hop " + "".join(f"{x:02X}" for x in f["hops"]))
    lines += [f"SET a1 {b['a1_count']}", f"SET grid {int(bool(b.get('grid')))}", f"SET lis {int(bool(b.get('listen')))}",
              f"SET cold {int(bool(b.get('cold_a1')))}", f"SET rc {int(bool(b.get('reconnect')))}"]
    return lines


def derived(c, src=CUSTOM):
    """Expected effective configuration (independent reference + explicit overrides) and its CFG digest."""
    f = encode(c); d = derive(*f["id"], addr0=f["a0"])
    addr = list(d["addr"])
    if f["ov"] & OV["crc"]: addr[4] = f["crc"]
    s = d["selector"]
    row = f["row"] if f["ov"] & OV["row"] else s % 5
    order = f["order"] if f["ov"] & OV["order"] else s & 3
    hops = [HOP_TABLE[row][i] for i in ORDERS[order]]
    if f["ov"] & OV["hops"]: hops = list(f["hops"])
    dg = fnv1a32(bytes([src, *addr, *hops, f["a1"], f["fl"]]))
    return {"selector": s, "row": row, "order": order, "order_name": ORDER_NAMES[order],
            "address": bytes(addr).hex().upper(), "hops": hops, "a1_count": f["a1"], "flags": f["fl"], "overrides": f["ov"],
            "overrides_in_effect": [k for k, v in OV.items() if f["ov"] & v],
            "expected_digest": f"{dg:08X}", "candidate_hash": f"{candidate_hash(c):08x}", "wire": wire(c)}


def preset_expected(n):
    """Expected CFG for a compiled preset applied as a preset (src = n)."""
    return derived(reference_candidate(n), src=n)


def parse_cfg(code):
    """'CFG;src=..;ad=..;...' -> dict, or None when src=--."""
    kv = dict(p.split("=", 1) for p in code.split(";")[1:] if "=" in p)
    if kv.get("src") in (None, "--"): return None
    return {"src": kv["src"], "address": kv["ad"], "row": int(kv["row"]), "order": int(kv["ord"]),
            "hops": [int(kv["hop"][i:i + 2], 16) for i in range(0, 8, 2)], "a1_count": int(kv["a1"]),
            "flags": int(kv["fl"], 16), "overrides": int(kv["ov"], 16), "bind_context": int(kv["bd"]), "digest": kv["dg"]}


if __name__ == "__main__":
    out = {"format": "rc-lab-reference-candidates/1", "note": "immutable; generated by milestone-e/backend/candidates.py",
           "candidates": []}
    for n in range(10):
        c = reference_candidate(n); c["derived_as_candidate"] = derived(c); c["derived_as_preset"] = preset_expected(n)
        out["candidates"].append(c)
    p = HERE.parent / "fixtures" / "reference_candidates.json"; p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out, indent=1) + "\n"); print("wrote", p)
