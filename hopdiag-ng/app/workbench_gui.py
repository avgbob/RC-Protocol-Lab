"""Experiment Workbench backend for the local application (Concept D).

Two parts, both loopback-only through hdng_app's existing token check:

1. ``/api/workbench/*``: the Milestone E GUI <-> backend interface (``milestone-e/GUI_BACKEND_INTERFACE.md``).
   - When ``milestone-e/backend/workbench_http.py`` is present, every request is delegated to it (``mode`` emulated or
     fixture, as that backend decides). The GUI is written against the documented interface only.
   - Until then, ``FixtureBackend`` below answers with ``mode: "fixture"`` ("Fixture data, no firmware"), the mode the
     interface itself defines. It talks to no firmware, no model and no port. It exists so that the GUI can be built and
     tested; it is not an experiment engine and is replaced, not extended, when the Milestone E backend lands.
     Candidate rules, derivation and hashes follow ``CANDIDATE_SCHEMA.md`` and ``RUNTIME_CONFIGURATION_CONTRACT.md``;
     derivation uses the primary session's independent reference ``milestone-e/reference/sgf22_f35_reference.py``.
   - ``mode: "serial"`` is refused (403 HARDWARE_NOT_AUTHORIZED) exactly as the interface states.

2. ``/api/campaign/<collection>/*``: radio-selected campaigns over the ten immutable reference presets. The operator
   selects the preset at the radio (EdgeTX receiver number) and records with the existing read-only P51 recorder (or
   imports a preserved capture). This module only *associates* a recorded session with a reference candidate,
   verifies the firmware's IDENT/EPOCH records against the reference derivation, attaches the existing p51_decide
   analysis, and writes an immutable run record. Operator observations are appended separately. It never opens a port.
   This is an intermediate capability for fixed presets; Milestone E runtime candidates supersede it.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ME = ROOT / "milestone-e"
sys.path.insert(0, str(ME / "reference"))
import sgf22_f35_reference as REF  # noqa: E402  (primary session's independent derivation)

LOCK = threading.RLock()


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def fnv1a32(data):
    h = 2166136261
    for b in data:
        h = ((h ^ (b & 0xFF)) * 16777619) & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------------------- reference presets
# RUNTIME_PARAMETER_INVENTORY.md §5 (immutable reference candidates): id, a1, grid, listen, reconnect, cold.
REF_ROWS = [
    ("RX00", "080014", 14, 0, 0, 0, 0, "stock P-51 identity"),
    ("RX01", "090013", 14, 0, 0, 0, 0, "novel identity, same hop row"),
    ("RX02", "090013", 28, 0, 0, 0, 0, "duration only"),
    ("RX03", "090013", 28, 0, 1, 0, 0, "confirmation listen"),
    ("RX04", "090013", 28, 1, 1, 0, 0, "stock handshake bundle"),
    ("RX05", "41000F", 14, 0, 0, 0, 0, "generated identity, row 0"),
    ("RX06", "41000F", 28, 1, 1, 0, 0, "generated identity, stock grid"),
    ("RX07", "090013", 0, 0, 0, 1, 0, "reconnect only"),
    ("RX08", "080014", 0, 0, 0, 1, 0, "reconnect only, stock identity"),
    ("RX09", "080014", 14, 0, 0, 0, 1, "cold A1 (conditional)"),
]
ERR_TEXT = {"INVALID_NOID": "the candidate has no identity", "PARAM_RANGE": "a value is out of range", "SYNTAX": "a value cannot be parsed",
            "INVALID_A1": "a1_count contradicts reconnect", "INVALID_COMBO": "these flags cannot be combined",
            "INVALID_HOPS": "hop channels must be four distinct channels 0–83"}


def reference_candidates():
    """The ten immutable references. Prefer the primary session's fixture file when it exists."""
    f = ME / "fixtures" / "reference_candidates.json"
    if f.is_file():
        data = json.loads(f.read_text(encoding="utf-8"))
        return data.get("candidates", data) if isinstance(data, dict) else data
    out = []
    for rx, ident, a1, grid, lis, rc, cold, label in REF_ROWS:
        c = {"format": "rc-lab-candidate/1", "candidate_id": "ref-" + rx, "label": f"{rx} · {label}", "protocol": "sgf22-f35",
             "aircraft_family": "P-51", "origin": {"kind": "reference", "of": rx}, "immutable": True,
             "identity": {"id": ident, "a0": "55"}, "overrides": {"crc": None, "row": None, "order": None, "hops": None},
             "bind": {"a1_count": a1, "grid": bool(grid), "listen": bool(lis), "cold_a1": bool(cold), "reconnect": bool(rc)},
             "notes": "RUNTIME_PARAMETER_INVENTORY.md §5"}
        c["derived"] = derive(c)
        out.append(c)
    return out


def preset_index(cand):
    o = (cand.get("origin") or {})
    m = re.fullmatch(r"RX(\d\d)", str(o.get("of") or "")) if cand.get("immutable") else None
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------------------- validation and derivation
def _hex(v, n):
    return isinstance(v, str) and re.fullmatch(r"[0-9A-Fa-f]{%d}" % n, v) is not None


def validate(c):
    errs = []

    def e(code, field, msg=None):
        errs.append({"code": code, "field": field, "message": msg or ERR_TEXT[code]})
    ident = (c.get("identity") or {})
    if not ident.get("id"):
        e("INVALID_NOID", "identity.id")
    elif not _hex(ident["id"], 6):
        e("SYNTAX", "identity.id", "identity must be six hex digits")
    if not _hex(ident.get("a0", "55"), 2):
        e("SYNTAX", "identity.a0", "a0 must be two hex digits")
    ov = c.get("overrides") or {}
    if ov.get("crc") is not None and not _hex(ov["crc"], 2):
        e("SYNTAX", "overrides.crc", "crc must be two hex digits or empty (derived)")
    for k, hi in (("row", 4), ("order", 3)):
        v = ov.get(k)
        if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi):
            e("PARAM_RANGE", "overrides." + k, f"{k} must be 0–{hi} or empty (derived)")
    h = ov.get("hops")
    if h is not None:
        if not (isinstance(h, list) and len(h) == 4 and all(isinstance(x, int) and not isinstance(x, bool) for x in h)):
            e("SYNTAX", "overrides.hops", "hops must be four channel numbers or empty (derived)")
        elif len(set(h)) != 4 or any(x < 0 or x > 83 for x in h):
            e("INVALID_HOPS", "overrides.hops")
    b = c.get("bind") or {}
    a1 = b.get("a1_count")
    if not (isinstance(a1, int) and not isinstance(a1, bool) and 0 <= a1 <= 40):
        e("PARAM_RANGE", "bind.a1_count", "a1_count must be 0–40")
    else:
        if b.get("reconnect") and a1 != 0:
            e("INVALID_A1", "bind.a1_count", "reconnect needs a1_count = 0")
        if not b.get("reconnect") and a1 == 0:
            e("INVALID_A1", "bind.a1_count", "a1_count = 0 is only valid with reconnect")
    if b.get("listen") and b.get("cold_a1"):
        e("INVALID_COMBO", "bind.cold_a1", "listen and cold_a1 cannot be combined")
    if b.get("reconnect") and (b.get("grid") or b.get("listen") or b.get("cold_a1")):
        e("INVALID_COMBO", "bind.reconnect", "reconnect excludes grid, listen and cold_a1")
    if c.get("aircraft_family") not in (None, "P-51", "F-35", "unknown"):
        e("SYNTAX", "aircraft_family", "aircraft_family must be P-51, F-35 or unknown")
    return errs


def derive(c, src_index=None):
    """Derived view (CANDIDATE_SCHEMA.md). src_index: preset number for the preset path, None for the candidate (CU) path."""
    ident = c["identity"]
    idb = bytes.fromhex(ident["id"])
    a0 = int(ident.get("a0", "55"), 16)
    d = REF.derive(idb[0], idb[1], idb[2], addr0=a0)
    ov = c.get("overrides") or {}
    row = ov["row"] if ov.get("row") is not None else d["row"]
    order = ov["order"] if ov.get("order") is not None else d["order"]
    hops = list(ov["hops"]) if ov.get("hops") is not None else [REF.HOP_TABLE[row][i] for i in REF.ORDERS[order]]
    crc = int(ov["crc"], 16) if ov.get("crc") is not None else d["addr"][4]
    addr = [a0, idb[0], idb[1], idb[2], crc]
    ovmask = (1 if ov.get("crc") is not None else 0) | (2 if ov.get("row") is not None else 0) | (4 if ov.get("order") is not None else 0) | \
             (8 if ov.get("hops") is not None else 0) | (16 if a0 != 0x55 else 0)
    b = c["bind"]
    fl = (1 if b.get("grid") else 0) | (2 if b.get("listen") else 0) | (4 if b.get("cold_a1") else 0) | (8 if b.get("reconnect") else 0)
    a1 = b["a1_count"]
    src = 0xFE if src_index is None else src_index
    digest = fnv1a32([src, *addr, *hops, a1, fl])
    chash = fnv1a32([1, 0xFE, *idb, a0, ovmask, crc, row, order, *hops, a1, fl])
    wire = ["SET id " + ident["id"].upper()]
    if a0 != 0x55:
        wire.append("SET a0 %02X" % a0)
    if ov.get("crc") is not None:
        wire.append("SET crc " + ov["crc"].upper())
    if ov.get("row") is not None:
        wire.append("SET row %d" % row)
    if ov.get("order") is not None:
        wire.append("SET ord %d" % order)
    if ov.get("hops") is not None:
        wire.append("SET hop " + "".join("%02X" % x for x in hops))
    wire += ["SET a1 %d" % a1, "SET grid %d" % (fl & 1), "SET lis %d" % (fl >> 1 & 1), "SET cold %d" % (fl >> 2 & 1), "SET rc %d" % (fl >> 3 & 1)]
    over = [k for k, bit in (("crc", 1), ("row", 2), ("order", 4), ("hops", 8), ("a0", 16)) if ovmask & bit]
    return {"selector": d["selector"], "row": row, "order": order, "order_name": REF.ORDER_NAMES[order],
            "derived_row": d["row"], "derived_order": d["order"], "derived_crc": "%02X" % d["addr"][4],
            "address": "".join("%02X" % x for x in addr), "hops": hops, "overrides_in_effect": over,
            "expected_digest": "%08X" % digest, "wire": wire, "candidate_hash": "%08x" % chash,
            "ident_record": {"id": (idb[0] << 16) | (idb[1] << 8) | idb[2], "crc": crc,
                             "hops": (hops[0] << 24) | (hops[1] << 16) | (hops[2] << 8) | hops[3]},
            "rule": "milestone-e/reference/sgf22_f35_reference.py"}


# ---------------------------------------------------------------------------- fixture backend (interface conformance only)
FIXTURE_CAPS = {
    "e1": {"fw": "p51r2e1", "classification": "development, hardware-unvalidated", "revision": "c4r2+e1", "supported": True,
           "fields": ["id", "a0", "crc", "row", "ord", "hop", "a1", "grid", "lis", "cold", "rc"]},
    "c4": {"fw": "p51r2c4", "classification": "candidate, under independent review, hardware-unvalidated", "revision": "c4r2", "supported": False,
           "fields": []},
}
OBS_KINDS = ("binding_confirmed", "control_response", "no_response", "aircraft_led", "note")
CONFIRM_KEYS = ("P", "M", "R", "F")


class Err(Exception):
    def __init__(self, status, code, message, recoverable=True, field=None):
        super().__init__(message)
        self.status, self.code, self.message, self.recoverable, self.field = status, code, message, recoverable, field


class FixtureBackend:
    MODE = "fixture"

    def __init__(self, root):
        self.root = Path(root) / "workbench"
        (self.root / "candidates").mkdir(parents=True, exist_ok=True)
        (self.root / "runs").mkdir(parents=True, exist_ok=True)
        self.s = None          # session
        self.t0 = time.monotonic()

    def ms(self):
        return int((time.monotonic() - self.t0) * 1000)

    # candidates
    def all_candidates(self):
        user = []
        for f in sorted((self.root / "candidates").glob("*.json")):
            c = json.loads(f.read_text(encoding="utf-8"))
            if not validate(c):
                c["derived"] = derive(c)
            user.append(c)
        return reference_candidates(), user

    def find(self, cid):
        refs, user = self.all_candidates()
        for c in refs + user:
            if c["candidate_id"] == cid:
                return c
        raise Err(404, "UNKNOWN_CANDIDATE", "no candidate " + cid)

    def store_candidate(self, body):
        if body.get("duplicate_of"):
            src = self.find(body["duplicate_of"])
            c = json.loads(json.dumps({k: v for k, v in src.items() if k != "derived"}))
            c.pop("candidate_id", None)
            c.update(immutable=False, origin={"kind": "duplicate", "of": src["candidate_id"]},
                     label=str(body.get("label") or (src.get("label", "") + " (copy)"))[:120])
        else:
            c = dict(body.get("candidate") or {})
            if c.get("immutable"):
                raise Err(400, "IMMUTABLE", "reference candidates cannot be created or changed")
        c["format"] = "rc-lab-candidate/1"
        c.setdefault("protocol", "sgf22-f35")
        c.setdefault("aircraft_family", "unknown")
        c.setdefault("overrides", {"crc": None, "row": None, "order": None, "hops": None})
        c.setdefault("identity", {"id": "", "a0": "55"})
        c.setdefault("origin", {"kind": "new"})
        errs = validate(c)
        if errs:
            raise Err(422, errs[0]["code"], errs[0]["message"], field=errs[0]["field"])
        prev = c.get("candidate_id")
        if prev and prev.startswith("ref-"):
            raise Err(400, "IMMUTABLE", "reference candidates cannot be changed; duplicate one")
        n = len(list((self.root / "candidates").glob("*.json"))) + 1
        c["candidate_id"] = "cand-%s-%02d" % (c["identity"]["id"].upper(), n)
        while (self.root / "candidates" / (c["candidate_id"] + ".json")).exists():
            n += 1
            c["candidate_id"] = "cand-%s-%02d" % (c["identity"]["id"].upper(), n)
        c["revision"] = {"created_utc": utc(), "supersedes": prev}
        c.pop("derived", None)
        (self.root / "candidates" / (c["candidate_id"] + ".json")).write_text(json.dumps(c, indent=1, sort_keys=True), encoding="utf-8")
        c["derived"] = derive(c)
        return c

    # session
    def capabilities(self):
        if not self.s:
            return {"format": "rc-lab-capabilities/1", "source": "none", "instrument": None, "control": None, "candidates": {"supported": False},
                    "observation": {"own_tx_log": False, "independent_rx": False}, "supplementary": [],
                    "note": "No control session is open. Open one to discover what the firmware says."}
        p = FIXTURE_CAPS[self.s["profile"]]
        return {"format": "rc-lab-capabilities/1", "source": "fixture",
                "instrument": {"role": "primary", "port": None, "transport": "fixture", "fw": p["fw"], "firmware_sha256": None,
                               "classification": p["classification"]},
                "control": {"protocol": 1, "presets": "0-9", "lease_max_s": 120, "link_ms": 2000, "commit_point": "restart", "revision": p["revision"]},
                "candidates": {"supported": p["supported"], "schema": 1 if p["supported"] else None, "fields": p["fields"],
                               "readback": "CFG" if p["supported"] else None, "digest": "fnv1a32-effective-v1" if p["supported"] else None},
                "observation": {"own_tx_log": True, "independent_rx": False}, "supplementary": []}

    def open(self, body):
        mode = body.get("mode", "fixture")
        if mode == "serial":
            raise Err(403, "HARDWARE_NOT_AUTHORIZED", "serial mode is disabled until hardware acceptance", recoverable=False)
        if mode == "emulated":
            raise Err(503, "BACKEND_UNAVAILABLE", "the emulated backend (milestone-e/backend) is not present in this build", recoverable=False)
        if mode != "fixture":
            raise Err(400, "SYNTAX", "mode must be fixture, emulated or serial")
        profile = body.get("fixture_profile", "e1")
        if profile not in FIXTURE_CAPS:
            raise Err(400, "SYNTAX", "fixture_profile must be e1 or c4")
        scen = body.get("fixture_scenario", "normal")
        if scen not in ("normal", "mismatch", "refused", "cancelled", "unknown"):
            raise Err(400, "SYNTAX", "unknown fixture_scenario")
        self.n_sessions = getattr(self, "n_sessions", 0) + 1
        self.s = {"session_id": "fx-%d-%d" % (int(time.time()) % 100000, self.n_sessions), "profile": profile, "scenario": scen, "ownership": "radio",
                  "lease_s": None, "transaction": None, "effective": self.baseline(), "edgetx": 0, "run": None}
        return {"session_id": self.s["session_id"], "capabilities": self.capabilities(), "ownership": "radio"}

    def baseline(self):
        c = reference_candidates()[0]
        d = derive(c, src_index=0)
        return {"src": "RX00", "address": d["address"], "row": d["row"], "order": d["order"], "hops": d["hops"],
                "a1_count": c["bind"]["a1_count"], "digest": d["expected_digest"], "fw_epoch": 1, "basis": "fixture: EdgeTX preset RX00 at open"}

    def need(self, armed=False):
        if not self.s:
            raise Err(409, "NO_SESSION", "open a session first")
        if armed and self.s["ownership"] != "computer":
            raise Err(409, "NOT_ARMED", "arm this run first (per-run authorization)")

    def arm(self, body):
        self.need()
        conf = body.get("confirmations") or {}
        if set(conf) != set(CONFIRM_KEYS) or not all(conf[k] is True for k in CONFIRM_KEYS):
            raise Err(422, "PREREQ_MISSING", "all four physical confirmations P, M, R and F are required for this run")
        lease = body.get("lease_s")
        if not (isinstance(lease, int) and not isinstance(lease, bool) and 1 <= lease <= 120):
            raise Err(422, "LEASE_RANGE", "lease_s must be 1–120 seconds", field="lease_s")
        self.s.update(ownership="computer", lease_s=lease)
        return {"ownership": "computer", "lease_s": lease}

    def apply(self, body):
        self.need(armed=True)
        c = self.find(str(body.get("candidate_id", "")))
        caps = FIXTURE_CAPS[self.s["profile"]]
        pre = preset_index(c)
        scen = self.s["scenario"]
        t = self.ms()
        tx = {"transaction_id": "tx-%04d" % (t % 10000), "candidate_id": c["candidate_id"], "states": [], "readback": None, "mismatch": None,
              "error": None, "basis_source": "fixture"}

        def st(state, basis, dt=0):
            tx["states"].append({"state": state, "basis": "fixture: " + basis, "host_ms": t + dt})
        if not caps["supported"] and pre is None:
            st("requested", "SET id answered ERR,SYNTAX on %s" % caps["fw"])
            tx.update(final="refused", error={"code": "SYNTAX", "message": "%s has no runtime candidates (CAPS without cv=1); reference presets only" % caps["fw"], "recoverable": True})
            self.s["transaction"] = tx
            return tx
        via_preset = pre is not None and not caps["supported"]
        d = derive(c, src_index=pre if via_preset else None)
        tx["candidate_hash"] = d["candidate_hash"]
        tx["expected"] = {"digest": d["expected_digest"], "address": d["address"], "hops": d["hops"]}
        st("requested", ("REQUESTED_RX%02d (SET preset)" % pre) if via_preset else "REQUESTED_CU (%d SET lines)" % len(d["wire"]))
        if scen == "refused":
            tx.update(final="refused", error={"code": "INVALID_COMBO", "message": "firmware VALIDATE refused the configuration", "recoverable": True})
            self.s["transaction"] = tx
            return tx
        tag = ("RX%02d" % pre) if via_preset else "CU"
        st("validated", "PENDING_%s_%s equals host hash" % (tag, d["candidate_hash"]), 40)
        st("pending", "firmware pending hash", 40)
        st("staged", "APPLIED_" + tag, 61)
        if scen == "cancelled":
            tx.update(final="cancelled", error={"code": "REVOKED_TX", "message": "the radio changed its receiver number before the commit point: 0 restarts", "recoverable": True})
            self.s.update(ownership="radio", transaction=tx)
            return tx
        st("applied", "STATUS act=RX%s after restart (e=7)" % tag.replace("RX", ""), 120)
        if via_preset or scen == "unknown":
            tx.update(final="unknown", error={"code": "NO_READBACK", "message": ("%s has no CFG readback: STATUS confirms the preset (BR-3), "
                      "identity only from the IDENT log" % caps["fw"]) if via_preset else "no CFG since the last restart", "recoverable": True})
            self.s["transaction"] = tx
            return tx
        rb = {"src": tag, "address": d["address"], "row": d["row"], "order": d["order"], "hops": list(d["hops"]), "a1_count": c["bind"]["a1_count"],
              "flags": {k: bool(c["bind"].get(k)) for k in ("grid", "listen", "cold_a1", "reconnect")}, "overrides": d["overrides_in_effect"],
              "digest": d["expected_digest"], "fw_epoch": 7}
        if scen == "mismatch":
            rb["hops"] = [rb["hops"][0], rb["hops"][2], rb["hops"][1], rb["hops"][3]]
            rb["digest"] = "%08X" % (int(rb["digest"], 16) ^ 0x5A5A)
            tx.update(final="mismatch", mismatch=["hops", "digest"], readback=rb)
            st("readback", "CFG dg=%s differs from host %s" % (rb["digest"], d["expected_digest"]), 141)
        else:
            tx.update(final="effective", readback=rb)
            st("effective", "CFG dg=%s equals independently derived %s" % (rb["digest"], d["expected_digest"]), 141)
            self.s["effective"] = rb
        self.s["transaction"] = tx
        return tx

    def state(self):
        if not self.s:
            return {"ownership": "radio", "transaction": None, "effective": None, "status": None, "session_id": None}
        return {"ownership": self.s["ownership"], "lease_s": self.s["lease_s"], "transaction": self.s["transaction"],
                "effective": self.s["effective"], "session_id": self.s["session_id"], "profile": self.s["profile"],
                "status": {"tx": "RX00", "arm": 1 if self.s["ownership"] == "computer" else 0, "basis": "fixture"},
                "run": self.s["run"]}

    def stop(self):
        if not self.s:
            return {"ownership": "radio", "effective": None}
        self.s.update(ownership="radio", lease_s=None, effective=self.baseline())
        if self.s["run"]:
            self.experiment_stop({"run_id": self.s["run"]}, reason="STOP CONTROL")
        return {"ownership": "radio", "effective": self.s["effective"], "basis": "fixture: STOPPED; revert to the EdgeTX preset through one restart"}

    def restore(self):
        self.need()
        self.s["effective"] = self.baseline()
        return {"effective": self.s["effective"], "basis": "fixture: SET preset RX00 → VALIDATE → APPLY, read back"}

    # experiment runs (per-run authorization, observations, immutable evidence)
    def expected_sentence(self, cid):
        return "I authorize this aircraft-off run of %s" % cid

    def experiment_start(self, body):
        self.need(armed=True)
        tx = self.s["transaction"] or {}
        cid = str(body.get("candidate_id", ""))
        if tx.get("candidate_id") != cid or tx.get("final") != "effective":
            raise Err(409, "NOT_EFFECTIVE", "the candidate is not the read-back effective configuration; apply and verify it first")
        want = self.expected_sentence(cid)
        if body.get("authorization_text") != want:
            raise Err(403, "AUTHORIZATION_REQUIRED", "type the authorization sentence exactly: " + want, field="authorization_text")
        run_id = "run-%s-%d" % (cid, int(time.time()))
        rec = {"format": "rc-lab-run/fixture", "run_id": run_id, "mode": self.MODE, "hardware": False, "candidate": self.find(cid),
               "transaction": tx, "authorization_text": body["authorization_text"], "definition_id": body.get("definition_id", "aircraft-off-observation"),
               "started_utc": utc(), "observations": [], "stopped_utc": None}
        (self.root / "runs" / (run_id + ".open.json")).write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
        self.s["run"] = run_id
        return {"run_id": run_id, "steps": [{"step": "observe", "text": "Watch the aircraft; record what you see. Answers are your statements."}]}

    def experiment_observation(self, body):
        run_id = str(body.get("run_id", ""))
        f = self.root / "runs" / (run_id + ".open.json")
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id) or not f.is_file():
            raise Err(409, "RUN_NOT_OPEN", "no open run " + run_id)
        if body.get("kind") not in OBS_KINDS:
            raise Err(422, "SYNTAX", "kind must be one of " + ", ".join(OBS_KINDS), field="kind")
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec["observations"].append({"step": body.get("step", "observe"), "kind": body["kind"], "value": str(body.get("value", ""))[:200],
                                    "note": str(body.get("note", ""))[:500], "by": "operator", "utc": utc()})
        f.write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
        return {"run_id": run_id, "observations": len(rec["observations"])}

    def experiment_stop(self, body, reason="operator"):
        run_id = str(body.get("run_id", ""))
        f = self.root / "runs" / (run_id + ".open.json")
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id) or not f.is_file():
            raise Err(409, "RUN_NOT_OPEN", "no open run " + run_id)
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec.update(stopped_utc=utc(), stop_reason=reason)
        text = json.dumps(rec, indent=1, sort_keys=True)
        final = self.root / "runs" / (run_id + ".json")
        with open(final, "x", encoding="utf-8") as out:      # immutable: written once
            out.write(text)
        (self.root / "runs" / (run_id + ".sha256")).write_text(sha256_text(text) + "  " + final.name + "\n", encoding="utf-8")
        f.unlink()
        if self.s and self.s.get("run") == run_id:
            self.s["run"] = None
        return {"run": rec}

    def evidence(self, run_id):
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id):
            raise Err(400, "SYNTAX", "bad run id")
        f = self.root / "runs" / (run_id + ".json")
        if not f.is_file():
            raise Err(404, "UNKNOWN_RUN", "no sealed run " + run_id)
        text = f.read_text(encoding="utf-8")
        return {"run": json.loads(text), "sha256": sha256_text(text)}

    def runs(self):
        out = []
        for f in sorted((self.root / "runs").glob("run-*.json")):
            if f.name.endswith(".open.json"):
                continue
            r = json.loads(f.read_text(encoding="utf-8"))
            out.append({"run_id": r["run_id"], "candidate_id": r["candidate"]["candidate_id"], "label": r["candidate"].get("label"),
                        "final": (r.get("transaction") or {}).get("final"), "observations": len(r["observations"]), "stopped_utc": r["stopped_utc"]})
        return out

    def handle(self, method, parts, body):
        key = (method, "/".join(parts))
        with LOCK:
            if key == ("GET", "capabilities"):
                return self.capabilities()
            if key == ("GET", "candidates"):
                refs, user = self.all_candidates()
                return {"references": refs, "candidates": user}
            if key == ("POST", "candidates"):
                return self.store_candidate(body)
            if key == ("POST", "validate"):
                c = body.get("candidate") or {}
                errs = validate(c)
                return {"valid": not errs, "errors": errs, "derived": None if errs else derive(c)}
            if key == ("POST", "session/open"):
                return self.open(body)
            if key == ("POST", "session/arm"):
                return self.arm(body)
            if key == ("POST", "apply"):
                return self.apply(body)
            if key == ("GET", "state"):
                return self.state()
            if key == ("POST", "stop"):
                return self.stop()
            if key == ("POST", "restore-baseline"):
                return self.restore()
            if key == ("POST", "experiment/start"):
                return self.experiment_start(body)
            if key == ("POST", "experiment/observation"):
                return self.experiment_observation(body)
            if key == ("POST", "experiment/stop"):
                return self.experiment_stop(body)
            if key == ("GET", "runs"):
                return {"runs": self.runs()}
            if method == "GET" and len(parts) == 2 and parts[0] == "evidence":
                return self.evidence(parts[1])
        raise Err(404, "UNKNOWN_ROUTE", "unknown workbench route " + "/".join(parts))


_BACKEND = {"impl": None}


def backend(root):
    if _BACKEND["impl"] is None:
        up = ME / "backend" / "workbench_http.py"
        if up.is_file():                       # the Milestone E backend, when the primary session publishes it
            sys.path.insert(0, str(up.parent))
            mod = importlib.import_module("workbench_http")
            _BACKEND["impl"] = ("upstream", mod)
        else:
            _BACKEND["impl"] = ("fixture", FixtureBackend(root))
    return _BACKEND["impl"]


def workbench_api(root, method, parts, body):
    kind, impl = backend(root)
    if kind == "upstream":
        out = impl.handle(method, "/api/workbench/" + "/".join(parts), body)   # interface: COORDINATION.md C-1
        return out
    try:
        out = impl.handle(method, parts, body)
        out = dict(out)
        out.update(ok=True, mode=impl.MODE, hardware=False)
        return out
    except Err as e:
        err = {"code": e.code, "message": e.message, "recoverable": e.recoverable}
        if e.field:
            err["field"] = e.field
        return {"ok": False, "mode": impl.MODE, "hardware": False, "error": err, "_status": e.status}


# ---------------------------------------------------------------------------- radio-selected preset campaigns
sys.path.insert(0, str(ROOT / "p51-v13" / "contributor-r2-run"))


def _campaign_dir(coll):
    d = Path(coll.dir) / "campaign"
    (d / "runs").mkdir(parents=True, exist_ok=True)
    return d


def _queue(coll):
    f = _campaign_dir(coll) / "queue.json"
    if f.is_file():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"format": "rc-lab-preset-campaign/1", "items": [], "history": []}


def _save_queue(coll, q):
    f = _campaign_dir(coll) / "queue.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(q, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, f)


def session_raw(session):
    p = Path(session.dir)
    for c in (p / "usb.raw", p / "recording" / "usb.raw"):
        if c.is_file():
            return c
    return None


def verify_identity(raw_bytes, ref):
    """Compare every IDENT record (and the EPOCH receiver number before it) with the reference derivation of `ref`."""
    import r2_evidence
    records, _, _ = r2_evidence.parse_raw(raw_bytes)
    want_rx = preset_index(ref)
    d = derive(ref, src_index=want_rx)
    exp = d["ident_record"]
    epochs, idents, last_epoch = [], [], None
    for r in records:
        if r.get("event") == "EPOCH":
            last_epoch = {"epoch": r.get("a"), "rx": r.get("b")}
            epochs.append(last_epoch)
        elif r.get("event") == "IDENT":
            a, b, c = r.get("a"), r.get("b"), r.get("c")
            got = {"id": "%06X" % a, "crc": "%02X" % b, "hops": [(c >> s) & 255 for s in (24, 16, 8, 0)]}
            match = a == exp["id"] and b == exp["crc"] and c == exp["hops"]
            idents.append({"seq": r.get("seq"), "epoch": last_epoch, "observed": got, "match": match})
    rx_match = [i for i in idents if i["epoch"] and i["epoch"]["rx"] == want_rx]
    target = rx_match or idents
    if not idents:
        verdict, basis = "no_ident", "the recording has no IDENT record (logging off, or no protocol restart recorded)"
    elif any(i["match"] for i in target):
        verdict = "verified"
        basis = "an IDENT record equals the reference derivation (id, CRC, hops)" + ("" if rx_match else "; no EPOCH names RX%02d" % want_rx)
    else:
        verdict, basis = "mismatch", "no IDENT record equals the reference derivation"
    return {"verdict": verdict, "basis": basis, "expected": {"id": ref["identity"]["id"].upper(), "crc": d["derived_crc"] if not d["overrides_in_effect"] else d["address"][-2:],
            "hops": d["hops"], "rx": want_rx}, "idents": idents, "epochs": epochs[-20:],
            "rule": "milestone-e/reference/sgf22_f35_reference.py", "source": "firmware diagnostic log (internal instrumentation, not independent RF observation)"}


def campaign_api(store, method, cid, parts, body):
    coll = store.open(cid)
    refs = {c["candidate_id"]: c for c in reference_candidates()}
    if method == "GET" and not parts:
        q = _queue(coll)
        return {"queue": q, "runs": campaign_runs(coll), "references": list(refs.values()), "transmitter": (coll.meta() or {}).get("transmitter")}
    if method == "POST" and parts == ["queue"]:
        with LOCK:
            q = _queue(coll)
            act = body.get("action")
            if act == "add":
                ref = body.get("candidate_id")
                if ref not in refs:
                    raise ValueError("only the ten reference presets can be queued in a radio-selected campaign")
                q["items"].append({"candidate_id": ref, "status": "queued", "added_utc": utc()})
            elif act in ("remove", "move", "status"):
                i = body.get("index")
                if not (isinstance(i, int) and 0 <= i < len(q["items"])):
                    raise ValueError("no such queue item")
                if act == "remove":
                    q["items"].pop(i)
                elif act == "move":
                    j = max(0, min(len(q["items"]) - 1, int(body.get("to", i))))
                    q["items"].insert(j, q["items"].pop(i))
                else:
                    s = body.get("status")
                    if s not in ("queued", "paused", "skipped", "active"):
                        raise ValueError("status must be queued, paused, skipped or active")
                    q["items"][i]["status"] = s
            else:
                raise ValueError("unknown queue action")
            q["history"].append({"utc": utc(), "action": act, "detail": {k: body.get(k) for k in ("candidate_id", "index", "to", "status") if k in body}})
            _save_queue(coll, q)
            return {"queue": q}
    if method == "POST" and parts == ["runs"]:
        ref = refs.get(body.get("candidate_id"))
        if not ref:
            raise ValueError("choose one of the ten reference presets")
        sess = coll.session(str(body.get("session_id", "")))
        raw = session_raw(sess)
        if raw is None:
            raise ValueError("that session has no P51 diagnostic recording (usb.raw)")
        data = raw.read_bytes()
        ident = verify_identity(data, ref)
        import p51_decide
        try:
            analysis = {k: v for k, v in p51_decide.analyse(str(raw.parent)).items() if k != "_records"}
        except Exception as exc:          # analysis is derived evidence; its failure is reported, not hidden
            analysis = {"error": str(exc)}
        dec = Path(p51_decide.__file__)
        cand = {k: v for k, v in ref.items() if k != "derived"}
        rec = {"format": "rc-lab-preset-run/1", "run_type": "radio-selected", "collection": coll.id, "session": sess.id,
               "candidate": cand, "candidate_sha256": sha256_text(canon(cand)), "derived": derive(ref, src_index=preset_index(ref)),
               "radio": {"receiver_number": preset_index(ref), "selected_by": "operator at the radio (EdgeTX)"},
               "raw": {"path": os.path.relpath(raw, coll.dir), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)},
               "identity_check": ident, "analysis": analysis,
               "analysis_version": {"module": "p51-v13/contributor-r2-run/p51_decide.py", "sha256": hashlib.sha256(dec.read_bytes()).hexdigest()},
               "transmitter": (sess.meta() or {}).get("transmitter"), "session_mode": (sess.meta() or {}).get("mode"),
               "instrument": (sess.meta() or {}).get("instrument"), "single_instrument": True,
               "limitations": ["the identity check uses the module's own diagnostic log (internal instrumentation); on-air transmission is not independently observed",
                               "the receiver number was set at the radio by the operator; the EPOCH record is the firmware's statement of which preset ran"],
               "created_utc": utc()}
        with LOCK:
            d = _campaign_dir(coll) / "runs"
            n = len(list(d.glob("PR*.json"))) + 1
            run_id = "PR%03d" % n
            rec["run_id"] = run_id
            text = json.dumps(rec, indent=1, sort_keys=True)
            with open(d / (run_id + ".json"), "x", encoding="utf-8") as out:       # immutable, written once
                out.write(text)
            (d / (run_id + ".sha256")).write_text(sha256_text(text) + "  " + run_id + ".json\n", encoding="utf-8")
            q = _queue(coll)
            for it in q["items"]:
                if it["candidate_id"] == ref["candidate_id"] and it["status"] in ("queued", "active"):
                    it["status"] = "recorded"
                    it.setdefault("runs", []).append(run_id)
                    break
            _save_queue(coll, q)
        return {"run": rec, "sha256": sha256_text(text)}
    if method == "GET" and len(parts) == 2 and parts[0] == "runs":
        return campaign_run(coll, parts[1])
    if method == "POST" and len(parts) == 3 and parts[0] == "runs" and parts[2] == "observation":
        run = campaign_run(coll, parts[1])
        kind = body.get("kind")
        if kind not in OBS_KINDS:
            raise ValueError("kind must be one of " + ", ".join(OBS_KINDS))
        obs = {"run_id": parts[1], "kind": kind, "value": str(body.get("value", ""))[:200], "note": str(body.get("note", ""))[:500],
               "by": "operator", "utc": utc()}
        with open(_campaign_dir(coll) / "observations.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(obs, sort_keys=True) + "\n")
        return {"observation": obs, "run": run["run"]["run_id"]}
    raise ValueError("unknown campaign route")


def campaign_runs(coll):
    out = []
    for f in sorted((_campaign_dir(coll) / "runs").glob("PR*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        out.append({"run_id": r["run_id"], "candidate_id": r["candidate"]["candidate_id"], "label": r["candidate"].get("label"),
                    "session": r["session"], "identity": r["identity_check"]["verdict"],
                    "verdicts": [e.get("verdict") for e in (r["analysis"].get("experiments") or [])], "created_utc": r["created_utc"]})
    return out


def campaign_run(coll, run_id):
    if not re.fullmatch(r"PR\d{3}", run_id):
        raise ValueError("bad run id")
    d = _campaign_dir(coll)
    f = d / "runs" / (run_id + ".json")
    if not f.is_file():
        raise KeyError("no run " + run_id)
    text = f.read_text(encoding="utf-8")
    seal = (d / "runs" / (run_id + ".sha256")).read_text(encoding="utf-8").split()[0]
    obs = []
    if (d / "observations.jsonl").is_file():
        obs = [json.loads(l) for l in (d / "observations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return {"run": json.loads(text), "sha256": sha256_text(text), "sealed_sha256": seal, "intact": seal == sha256_text(text),
            "observations": [o for o in obs if o["run_id"] == run_id]}
