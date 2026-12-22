"""Experiment Workbench backend adapter for the local application (Concept D).

Two parts, both loopback-only behind hdng_app's existing token check.

1. ``/api/workbench/*``: the Milestone E GUI <-> backend interface (``milestone-e/GUI_BACKEND_INTERFACE.md``,
   contract ``RUNTIME_CONFIGURATION_CONTRACT.md`` draft 2).
   - When ``milestone-e/backend/workbench_http.py`` exists, every request is delegated to it (COORDINATION.md C-1).
   - Until then ``FixtureBackend`` answers with ``mode: "fixture"`` ("Fixture data, no firmware"). It has no transport,
     no protocol model and no firmware: it is an interface-conformance double for building and testing the GUI. It is
     replaced, not extended, when the Milestone E backend lands, and it says nothing about any firmware image (in
     particular it does not imply that a rejected image has been corrected).
   - Candidate validation, derivation, wire encoding, hashes and the expected CFG digest are the primary session's
     ``milestone-e/backend/candidates.py`` (independent reference derivation). This module does not reimplement them.
   - ``mode: "serial"`` is refused (403 HARDWARE_NOT_AUTHORIZED). The per-run authorization sentence of the fixture is a
     labelled placeholder (``authorization_placeholder: true``); it is not an operational authorization.

2. ``/api/campaign/<collection>/*``: radio-selected campaigns over the ten immutable reference presets (intermediate
   capability; Milestone E runtime candidates supersede it). The operator selects the preset at the radio and records
   with the existing read-only recorder (or imports a preserved capture); this module associates the session with a
   reference candidate, checks the firmware's IDENT/EPOCH records against the reference derivation, attaches the
   existing p51_decide analysis and writes an immutable run record. It never opens a port.
"""
from __future__ import annotations

import copy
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
for _p in (ME / "backend", ME / "reference", ROOT / "p51-v13" / "contributor-r2-run", ROOT / "p51-v13" / "r2-research"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import candidates as CAND  # noqa: E402  (primary session: rc-lab-candidate/1 host side)

LOCK = threading.RLock()
OBS_KINDS = ("binding_confirmed", "control_response", "no_response", "aircraft_led", "note")
CONFIRM_KEYS = ("P", "M", "R", "F")


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------- candidates (primary session's module)
def preset_index(c):
    o = (c or {}).get("origin") or {}
    if c and c.get("immutable") and o.get("kind") == "reference" and isinstance(o.get("preset"), int):
        return o["preset"]
    return None


def view(c, src=CAND.CUSTOM):
    """CAND.derived plus two presentation helpers: the rule's own values (what an override replaces) and the IDENT record
    the firmware logger must write for this configuration."""
    d = CAND.derived(c, src)
    plain = copy.deepcopy(c)
    plain["overrides"] = {"crc": None, "row": None, "order": None, "hops": None}
    rule = CAND.derived(plain, src)
    a = bytes.fromhex(d["address"])
    h = d["hops"]
    d["rule_defaults"] = {"crc": rule["address"][-2:], "row": rule["row"], "order": rule["order"], "hops": rule["hops"]}
    d["ident_record"] = {"id": (a[1] << 16) | (a[2] << 8) | a[3], "crc": a[4], "hops": (h[0] << 24) | (h[1] << 16) | (h[2] << 8) | h[3]}
    d["rule"] = "milestone-e/backend/candidates.py + milestone-e/reference/sgf22_f35_reference.py"
    return d


def reference_candidates():
    f = ME / "fixtures" / "reference_candidates.json"
    data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    refs = data["candidates"] if data else [CAND.reference_candidate(n) for n in range(10)]
    out = []
    for c in refs:
        c = {k: v for k, v in c.items() if not k.startswith("derived")}
        c["derived"] = view(c)                                  # as a runtime candidate (src CU)
        c["derived_as_preset"] = view(c, src=preset_index(c))   # applied as the compiled preset (src RXnn)
        out.append(c)
    return out


def validate(c):
    c = dict(c)
    c.setdefault("format", CAND.FORMAT)
    return CAND.validate(c)


# ---------------------------------------------------------------------------- fixture backend (interface conformance only)
FIXTURE_CAPS = {
    "e1": {"fw": "p51r2e1", "classification": "development, never flashed, not reviewed", "revision": "c4r2+e1", "supported": True,
           "fields": ["id", "a0", "crc", "row", "ord", "hop", "a1", "grid", "lis", "cold", "rc"], "bind_window_max_s": 30},
    "c4": {"fw": "p51r2c4", "classification": "candidate, not accepted (independent review)", "revision": "c4r2", "supported": False,
           "fields": [], "bind_window_max_s": None},
}
SCENARIOS = ("normal", "mismatch", "refused", "cancelled", "unknown", "delayed", "disconnect", "stale", "bd2_effective",
             # deliberate contract violations for the GUI's PG-2/PG-3 acceptance tests: the answer says "effective" (or is
             # mislabelled) although its own data contradicts it. The GUI must never believe them.
             "lie_no_readback", "lie_digest", "lie_src", "lie_no_bind", "label_contradictory", "label_missing")
PLACEHOLDER_SENTENCE = "I authorize this aircraft-off run of {cid}"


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
        self.s = None
        self.gen = 0
        self.prev_session = None
        self.t0 = time.monotonic()
        self.cancel = threading.Event()

    def ms(self):
        return int((time.monotonic() - self.t0) * 1000)

    # ---------------------------------------------------------------- candidates
    def all_candidates(self):
        user = []
        for f in sorted((self.root / "candidates").glob("*.json")):
            c = json.loads(f.read_text(encoding="utf-8"))
            if not validate(c):
                c["derived"] = view(c)
            user.append(c)
        return reference_candidates(), user

    def find(self, cid):
        refs, user = self.all_candidates()
        for c in refs + user:
            if c["candidate_id"] == cid:
                return c
        raise Err(404, "UNKNOWN_CANDIDATE", "no candidate " + str(cid))

    def _new_id(self, ident):
        n = len(list((self.root / "candidates").glob("*.json"))) + 1
        while (self.root / "candidates" / ("cand-%s-%02d.json" % (ident, n))).exists():
            n += 1
        return "cand-%s-%02d" % (ident, n)

    def store_candidate(self, body):
        if body.get("duplicate_of"):
            src = self.find(body["duplicate_of"])
            base = {k: v for k, v in src.items() if not k.startswith("derived")}
            c = CAND.duplicate(base, self._new_id(src["identity"]["id"].upper()), str(body.get("label") or "")[:120] or None)
            prev = None
        else:
            c = {k: v for k, v in dict(body.get("candidate") or {}).items() if not k.startswith("derived")}
            prev = c.get("candidate_id")
            if c.get("immutable") or (prev or "").startswith("ref-"):
                raise Err(400, "IMMUTABLE", "reference candidates cannot be changed; duplicate one")
            c.setdefault("format", CAND.FORMAT)
            c.setdefault("protocol", "sgf22-f35")
            c.setdefault("aircraft_family", "unknown")
            c.setdefault("origin", {"kind": "new"})
            c["immutable"] = False
            errs = validate(c)
            if errs:
                raise Err(422, errs[0]["code"], errs[0]["message"], field=errs[0]["field"])
            c["candidate_id"] = self._new_id(c["identity"]["id"].upper())
        c["revision"] = {"created_utc": utc(), "supersedes": prev}
        (self.root / "candidates" / (c["candidate_id"] + ".json")).write_text(json.dumps(c, indent=1, sort_keys=True), encoding="utf-8")
        c["derived"] = view(c)
        return c

    # ---------------------------------------------------------------- session, ownership, revocation
    def capabilities(self):
        if not self.s:
            return {"format": "rc-lab-capabilities/1", "source": "none", "instrument": None, "control": None, "candidates": {"supported": False},
                    "observation": {"own_tx_log": False, "independent_rx": False}, "supplementary": [],
                    "note": "No control session is open. Open one to read what the firmware says."}
        p = FIXTURE_CAPS[self.s["profile"]]
        return {"format": "rc-lab-capabilities/1", "source": "fixture", "session_id": self.s["session_id"], "generation": self.s["generation"],
                "authorization": {"run_sentence": PLACEHOLDER_SENTENCE, "placeholder": True, "operational": False},
                "instrument": {"role": "primary", "port": None, "transport": "fixture", "fw": p["fw"], "firmware_sha256": None, "classification": p["classification"]},
                "control": {"protocol": 1, "presets": "0-9", "lease_max_s": 120, "link_ms": 2000, "commit_point": "restart", "revision": p["revision"],
                            "bind_window_max_s": p["bind_window_max_s"]},
                "candidates": {"supported": p["supported"], "schema": 1 if p["supported"] else None, "fields": p["fields"],
                               "readback": "CFG" if p["supported"] else None, "digest": "fnv1a32-effective-v1" if p["supported"] else None},
                "observation": {"own_tx_log": True, "independent_rx": False}, "supplementary": []}

    def baseline(self, bd=0, why="CFG at open"):
        """What CFG reports for the EdgeTX preset (RX00 in the fixture). None on firmware without CFG."""
        if not FIXTURE_CAPS[self.s["profile"]]["supported"]:
            return None
        d = view(CAND.reference_candidate(0), src=0)
        return {"src": "RX00", "address": d["address"], "row": d["row"], "order": d["order"], "hops": d["hops"], "a1_count": d["a1_count"],
                "flags": d["flags"], "overrides": d["overrides"], "bind_context": bd, "digest": d["expected_digest"], "fw_epoch": self.ms() // 1000 + 1,
                "basis": "fixture: " + why}

    def open(self, body):
        mode = body.get("mode", "fixture")
        if mode == "serial":
            raise Err(403, "HARDWARE_NOT_AUTHORIZED", "serial mode is disabled until firmware acceptance and operator authorization", recoverable=False)
        if mode == "emulated":
            raise Err(503, "BACKEND_UNAVAILABLE", "the emulated backend (milestone-e/backend) is not present in this build", recoverable=False)
        if mode != "fixture":
            raise Err(400, "SYNTAX", "mode must be fixture, emulated or serial")
        profile = body.get("fixture_profile", "e1")
        if profile not in FIXTURE_CAPS:
            raise Err(400, "SYNTAX", "fixture_profile must be e1 or c4")
        scen = body.get("fixture_scenario", "normal")
        if scen not in SCENARIOS:
            raise Err(400, "SYNTAX", "fixture_scenario must be one of " + ", ".join(SCENARIOS))
        if self.s and self.s.get("run"):
            self._seal(self.s["run"], "connection boundary: a new session was opened")
        self.cancel.set()                             # a staged APPLY of the previous session never commits
        self.gen += 1
        self.prev_session = self.s["session_id"] if self.s else None
        self.s = {"session_id": "fx-%d-%d" % (int(time.time()) % 100000, self.gen), "generation": self.gen, "profile": profile, "scenario": scen,
                  "ownership": "radio", "lease_until": None, "lease_s": None, "transaction": None, "run": None, "revoked": None, "connection": "open"}
        self.s["effective"] = self.baseline()
        return {"session_id": self.s["session_id"], "generation": self.gen, "capabilities": self.capabilities(), "ownership": "radio",
                "note": "a new session believes no earlier configuration: CFG was read at open" if self.s["effective"] else "no CFG on this firmware: the effective configuration is unknown"}

    def _tick(self):
        s = self.s
        if s and s["ownership"] == "computer" and s["lease_until"] and time.monotonic() >= s["lease_until"]:
            self._revoke("LEASE")

    def lease_left(self):
        s = self.s
        return max(0, int(round(s["lease_until"] - time.monotonic()))) if s and s["lease_until"] else None

    def _revoke(self, why, bd=0):
        s = self.s
        self.cancel.set()
        s.update(ownership="radio", lease_until=None, lease_s=None, revoked={"reason": "REVOKED_" + why, "utc": utc()})
        tx = s["transaction"]
        if tx and tx.get("final") is None:
            tx.update(final="cancelled", error={"code": "REVOKED_" + why, "message": "revoked before the commit point: 0 restarts", "recoverable": True})
        s["effective"] = self.baseline(bd=bd, why=("radio bind: the EdgeTX preset runs, REVOKED_BIND" if bd == 2 else "revert to the EdgeTX preset after REVOKED_" + why))
        if tx and tx.get("final") == "effective":
            tx["revoked"] = s["revoked"]
        if s["run"]:
            self._seal(s["run"], "revoked: REVOKED_" + why)

    def need(self, armed=False):
        if not self.s:
            raise Err(409, "NO_SESSION", "open a session first")
        if self.s["connection"] != "open":
            raise Err(409, "CONNECTION_LOST", "the connection was lost: open a new session (HELLO) and read back")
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
        self.s.update(ownership="computer", lease_s=lease, lease_until=time.monotonic() + lease, revoked=None)
        return {"ownership": "computer", "lease_s": lease}

    # ---------------------------------------------------------------- apply (transaction)
    def apply(self, body):
        with LOCK:
            self._tick()
            self.need(armed=True)
            s = self.s
            c = self.find(str(body.get("candidate_id", "")))
            caps = FIXTURE_CAPS[s["profile"]]
            pre = preset_index(c)
            bind_s = body.get("bind_s")
            t = self.ms()
            tx = {"transaction_id": "tx-%05d" % (t % 100000), "candidate_id": c["candidate_id"], "session_id": s["session_id"], "generation": s["generation"],
                  "states": [], "readback": None, "expected": None, "mismatch": None, "error": None, "final": None, "basis_source": "fixture",
                  "bind": {"requested_s": bind_s, "context": None}}

            def st(state, basis, dt=0):
                tx["states"].append({"state": state, "basis": "fixture: " + basis, "host_ms": t + dt})
            s["transaction"] = tx
            self.cancel.clear()
            if bind_s is not None:
                if not caps["bind_window_max_s"] or not caps["supported"]:
                    tx.update(final="refused", error={"code": "SYNTAX", "message": "a computer-initiated bind needs a runtime candidate on p51r2e1", "recoverable": True})
                    return tx
                if not (isinstance(bind_s, int) and not isinstance(bind_s, bool) and 1 <= bind_s <= caps["bind_window_max_s"]):
                    tx.update(final="refused", error={"code": "SYNTAX", "message": "the bind window must be 1–%d s" % caps["bind_window_max_s"], "recoverable": True, "field": "bind_s"})
                    return tx
                if bind_s > (self.lease_left() or 0):
                    tx.update(final="refused", error={"code": "BIND_EXCEEDS_LEASE", "message": "the bind window is longer than the lease remaining", "recoverable": True, "field": "bind_s"})
                    return tx
            if not caps["supported"] and pre is None:
                st("requested", "SET id answered ERR,SYNTAX on %s" % caps["fw"])
                tx.update(final="refused", error={"code": "SYNTAX", "message": "%s has no runtime candidates (CAPS without cv=1): reference presets only" % caps["fw"], "recoverable": True})
                return tx
            via_preset = pre is not None and not caps["supported"]
            d = view(c, src=pre if via_preset else CAND.CUSTOM)
            tag = ("RX%02d" % pre) if via_preset else "CU"
            tx.update(candidate_hash=d["candidate_hash"], expected={"src": tag, "digest": d["expected_digest"], "address": d["address"], "hops": d["hops"],
                                                                     "bind_context": 1 if bind_s else 0})
            st("requested", ("REQUESTED_%s (SET preset)" % tag) if via_preset else "REQUESTED_CU (%d SET lines)" % len(d["wire"]))
            scen = s["scenario"]
            if scen == "refused":
                tx.update(final="refused", error={"code": "INVALID_COMBO", "message": "firmware VALIDATE refused the configuration", "recoverable": True})
                return tx
            st("validated", "PENDING_%s_%s equals host hash %s" % (tag, d["candidate_hash"], d["candidate_hash"]), 40)
            st("pending", "firmware pending hash", 40)
            if s["run"]:                                 # PG-1: a new configuration replaces the one an open run is about
                self._seal(s["run"], "interrupted: REPLACED by " + c["candidate_id"])
            st("staged", "APPLIED_%s%s" % (tag, (";bind=%d" % bind_s) if bind_s else ""), 61)
            if scen == "cancelled":
                self._revoke("TX")
                return tx
            if scen == "disconnect":
                self.cancel.set()
                s.update(connection="lost", ownership="radio", lease_until=None, lease_s=None, revoked={"reason": "REVOKED_USB", "utc": utc()}, effective=None)
                tx.update(final="unknown", error={"code": "CONNECTION_LOST", "message": "the USB connection was lost after APPLY was staged: the firmware revokes (USB) and reverts; reconnect, HELLO and read back", "recoverable": True})
                return tx
            delayed = scen == "delayed"
        if delayed:                                      # the commit point arrives late; STOP CONTROL may come first
            for _ in range(30):
                if self.cancel.wait(0.1):
                    break
        with LOCK:
            if self.s is not s or s["generation"] != tx["generation"]:
                if tx["final"] is None:
                    tx.update(final="cancelled", error={"code": "REVOKED_USB", "message": "a new connection began before the commit point", "recoverable": True})
                return tx
            if self.cancel.is_set() or tx["final"] is not None or s["ownership"] != "computer":
                if tx["final"] is None:
                    tx.update(final="cancelled", error={"code": "REVOKED_STOP", "message": "STOP CONTROL before the commit point: the stage was withdrawn, 0 restarts", "recoverable": True})
                return tx
            st("applied", "STATUS act=%s after restart" % ("RX" + tag[2:] if via_preset else "RXCU"), 120 + (3000 if delayed else 0))
            if via_preset or scen == "unknown":
                tx.update(final="unknown", error={"code": "NO_READBACK", "message": ("%s has no CFG readback: STATUS confirms the preset (BR-3); identity only from the IDENT log" % caps["fw"])
                          if via_preset else "no CFG since the last restart", "recoverable": True})
                return tx
            bd = 1 if bind_s else 0
            if scen == "bd2_effective":                  # contract violation on purpose (CF-13 test): the GUI must not show it as effective
                bd = 2
            rb = {"src": tag, "address": d["address"], "row": d["row"], "order": d["order"], "hops": list(d["hops"]), "a1_count": d["a1_count"], "flags": d["flags"],
                  "overrides": d["overrides"], "bind_context": bd, "digest": d["expected_digest"], "fw_epoch": self.ms() // 1000 + 2}
            tx["bind"]["context"] = bd
            if scen == "mismatch":
                rb["hops"] = [rb["hops"][0], rb["hops"][2], rb["hops"][1], rb["hops"][3]]
                rb["digest"] = "%08X" % (int(rb["digest"], 16) ^ 0x5A5A)
                tx.update(final="mismatch", mismatch=["hops", "digest"], readback=rb)
                st("readback", "CFG dg=%s differs from host %s" % (rb["digest"], d["expected_digest"]), 141)
                return tx
            if scen == "lie_digest":
                rb["digest"] = "DEADBEEF"
            elif scen == "lie_src":
                rb.update({k: v for k, v in self.baseline().items() if k in ("src", "address", "digest", "hops")})
            elif scen == "lie_no_bind":
                rb["bind_context"] = 0
            tx["readback"] = None if scen == "lie_no_readback" else rb
            st("effective", "CFG dg=%s equals independently derived %s; src=%s; bd=%d" % (rb["digest"], d["expected_digest"], tag, bd), 141)
            tx["final"] = "effective"
            s["effective"] = rb
            if scen == "stale":                          # the reply arrives after a reconnect: the client must discard it
                stale = copy.deepcopy(tx)
                s["transaction"] = None
                self.gen += 1
                s.update(ownership="radio", lease_until=None, lease_s=None, generation=self.gen, effective=self.baseline(why="CFG after reconnect"),
                         session_id="fx-%d-%d" % (int(time.time()) % 100000, self.gen), revoked={"reason": "REVOKED_USB", "utc": utc()})
                return stale                             # carries the earlier session_id and generation
            return tx

    def state(self):
        if not self.s:
            return {"ownership": "radio", "transaction": None, "effective": None, "status": None, "session_id": None, "connection": "closed"}
        self._tick()
        s = self.s
        return {"ownership": s["ownership"], "lease_s": self.lease_left(), "transaction": s["transaction"], "effective": s["effective"],
                "session_id": s["session_id"], "generation": s["generation"], "profile": s["profile"], "connection": s["connection"], "revoked": s["revoked"],
                "status": {"tx": "RX00", "arm": 1 if s["ownership"] == "computer" else 0, "basis": "fixture"}, "run": s["run"]}

    def stop(self):
        self.cancel.set()                                # withdraws a staged APPLY that has not reached its commit point
        with LOCK:
            if not self.s:
                return {"ownership": "radio", "effective": None}
            run = self.s["run"]
            tx = self.s["transaction"]
            if tx and tx.get("final") == "effective" and not tx.get("revoked"):
                tx["revoked"] = {"reason": "STOPPED", "utc": utc()}    # PG-1: STOP reverts to the EdgeTX preset
            self.s.update(ownership="radio", lease_until=None, lease_s=None, revoked={"reason": "STOPPED", "utc": utc()})
            if self.s["connection"] == "open":
                self.s["effective"] = self.baseline(why="STOPPED: revert to the EdgeTX preset through one restart")
            if run:
                self._seal(run, "STOP CONTROL")
            return {"ownership": "radio", "effective": self.s["effective"], "note": "STOP CONTROL ends computer control; the module keeps transmitting the EdgeTX configuration (not RF off)"}

    def restore(self):
        self.need()
        tx = self.s["transaction"]
        if tx and tx.get("final") == "effective" and not tx.get("revoked"):
            tx["revoked"] = {"reason": "RESTORED_BASELINE", "utc": utc()}   # PG-1: the candidate no longer runs
        if self.s["run"]:
            self._seal(self.s["run"], "interrupted: RESTORED_BASELINE")
        self.s["effective"] = self.baseline(why="SET preset RX00 → VALIDATE → APPLY, read back")
        return {"effective": self.s["effective"]}

    def inject(self, body):
        """Fixture-only test hook (COORDINATION.md C-12): radio-side and transport events."""
        self.need()
        ev = body.get("event")
        if ev == "radio_tx_change":
            self._revoke("TX")
        elif ev == "radio_bind":
            self._revoke("BIND", bd=2)                   # D2: the radio's bind runs the EdgeTX identity
        elif ev == "usb_loss":
            self.cancel.set()
            if self.s["run"]:
                self._seal(self.s["run"], "connection lost")
            self.s.update(connection="lost", ownership="radio", lease_until=None, lease_s=None, revoked={"reason": "REVOKED_USB", "utc": utc()}, effective=None)
        elif ev == "lease_expiry":
            self.s["lease_until"] = time.monotonic() - 1
            self._tick()
        else:
            raise Err(400, "SYNTAX", "event must be radio_tx_change, radio_bind, usb_loss or lease_expiry")
        return self.state()

    # ---------------------------------------------------------------- runs (per-run authorization, observations, sealed evidence)
    def experiment_start(self, body):
        self._tick()
        self.need(armed=True)
        tx = self.s["transaction"] or {}
        cid = str(body.get("candidate_id", ""))
        if tx.get("candidate_id") != cid or tx.get("final") != "effective" or tx.get("revoked") or tx.get("session_id") != self.s["session_id"]:
            raise Err(409, "NOT_EFFECTIVE", "the candidate is not the read-back effective configuration of this session; apply and verify it first")
        if self.s["run"]:
            raise Err(409, "RUN_OPEN", "run %s is still open; stop it first" % self.s["run"])
        now = self._cfg_now()                            # PG-1: what the (fixture) module reports at this moment
        rb = tx.get("readback") or {}
        if now is None or now != {k: rb.get(k) for k in ("src", "digest", "bind_context", "fw_epoch")}:
            raise Err(409, "NOT_EFFECTIVE", "the module does not report the verified configuration now; apply and verify it again")
        want = PLACEHOLDER_SENTENCE.format(cid=cid)
        if body.get("authorization_text") != want:
            raise Err(403, "AUTHORIZATION_REQUIRED", "type the fixture placeholder sentence exactly: " + want, field="authorization_text")
        run_id = "run-%s-%d" % (cid, int(time.time() * 1000) % 10 ** 10)
        rec = {"format": "rc-lab-run/fixture", "run_id": run_id, "mode": self.MODE, "hardware": False, "session_id": self.s["session_id"],
               "candidate": {k: v for k, v in self.find(cid).items() if k != "derived_as_preset"}, "transaction": tx,
               "authorization": {"text": body["authorization_text"], "placeholder": True, "operational": False},
               "definition_id": body.get("definition_id", "aircraft-off-observation"), "started_utc": utc(), "observations": [], "stopped_utc": None,
               "diagnostic": {"present": False, "ident_records": 0, "reason": "fixture mode: no firmware, so no diagnostic log; a real run keeps the module's P lines and the IDENT record of the restart"},
               "evidence_complete": False, "continuity": {"start_cfg": now}}
        (self.root / "runs" / (run_id + ".open.json")).write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
        self.s["run"] = run_id
        return {"run_id": run_id, "authorization_placeholder": True,
                "steps": [{"step": "observe", "text": "Watch the aircraft; record what you see. Answers are your statements."}]}

    def experiment_observation(self, body):
        run_id = str(body.get("run_id", ""))
        f = self.root / "runs" / (run_id + ".open.json")
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id) or not f.is_file():
            raise Err(409, "RUN_NOT_OPEN", "no open run " + run_id + " (finished, revoked or never started)")
        if body.get("kind") not in OBS_KINDS:
            raise Err(422, "SYNTAX", "kind must be one of " + ", ".join(OBS_KINDS), field="kind")
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec["observations"].append({"step": body.get("step", "observe"), "kind": body["kind"], "value": str(body.get("value", ""))[:200],
                                    "note": str(body.get("note", ""))[:500], "by": "operator", "utc": utc()})
        f.write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
        return {"run_id": run_id, "observations": len(rec["observations"])}

    def _cfg_now(self):
        e = self.s and self.s["connection"] == "open" and self.s.get("effective")
        return {k: e.get(k) for k in ("src", "digest", "bind_context", "fw_epoch")} if e else None

    def _continuity(self, run_id):
        """PG-1, as the Milestone E backend: the operator's stop is complete only if the configuration never changed."""
        f = self.root / "runs" / (run_id + ".open.json")
        if not f.is_file():
            return "operator"
        if not self.s or self.s.get("run") != run_id:
            why = "the run does not belong to this backend's open session"
        else:
            self._tick()
            if not f.is_file():
                return "operator"                        # a revocation found by the tick sealed it with its own reason
            start = json.loads(f.read_text(encoding="utf-8")).get("continuity", {}).get("start_cfg")
            if self.s["connection"] != "open" or self.s["ownership"] != "computer":
                why = "computer control ended before the stop"
            elif start is None or self._cfg_now() != start:
                why = "the configuration at the end differs from the start"
            else:
                return "operator"
        return "incomplete: " + why

    def _seal(self, run_id, reason):
        f = self.root / "runs" / (run_id + ".open.json")
        if not f.is_file():
            return None
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec.update(stopped_utc=utc(), stop_reason=reason, aborted=reason != "operator")
        text = json.dumps(rec, indent=1, sort_keys=True)
        final = self.root / "runs" / (run_id + ".json")
        with open(final, "x", encoding="utf-8") as out:          # immutable: written once
            out.write(text)
        (self.root / "runs" / (run_id + ".sha256")).write_text(sha256_text(text) + "  " + final.name + "\n", encoding="utf-8")
        f.unlink()
        if self.s and self.s.get("run") == run_id:
            self.s["run"] = None
        return rec

    def experiment_stop(self, body):
        run_id = str(body.get("run_id", ""))
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id):
            raise Err(400, "SYNTAX", "bad run id")
        with LOCK:
            rec = self._seal(run_id, self._continuity(run_id))
        if rec is None:
            f = self.root / "runs" / (run_id + ".json")
            if f.is_file():
                return {"run": json.loads(f.read_text(encoding="utf-8")), "already_sealed": True}
            raise Err(409, "RUN_NOT_OPEN", "no open run " + run_id)
        return {"run": rec}

    def evidence(self, run_id):
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id):
            raise Err(400, "SYNTAX", "bad run id")
        f = self.root / "runs" / (run_id + ".json")
        if not f.is_file():
            raise Err(404, "UNKNOWN_RUN", "no sealed run " + run_id)
        text = f.read_text(encoding="utf-8")
        seal = (self.root / "runs" / (run_id + ".sha256")).read_text(encoding="utf-8").split()[0]
        return {"run": json.loads(text), "sha256": sha256_text(text), "sealed_sha256": seal, "intact": seal == sha256_text(text)}

    def runs(self):
        out = []
        for f in sorted((self.root / "runs").glob("run-*.json")):
            r = json.loads(f.read_text(encoding="utf-8"))
            if f.name.endswith(".open.json"):            # PG-1: never sealed; kept and listed as incomplete
                mine = bool(self.s and self.s.get("run") == r["run_id"])
                out.append({"run_id": r["run_id"], "candidate_id": r["candidate"]["candidate_id"], "label": r["candidate"].get("label"),
                            "final": (r.get("transaction") or {}).get("final"), "observations": len(r["observations"]), "stopped_utc": None,
                            "stop_reason": None if mine else "not sealed: the backend stopped while the run was open", "aborted": None if mine else True,
                            "evidence_complete": False, "open": mine, "sealed": False, "mode": r.get("mode")})
                continue
            out.append({"run_id": r["run_id"], "candidate_id": r["candidate"]["candidate_id"], "label": r["candidate"].get("label"),
                        "final": (r.get("transaction") or {}).get("final"), "observations": len(r["observations"]), "stopped_utc": r["stopped_utc"],
                        "stop_reason": r.get("stop_reason"), "aborted": r.get("aborted"), "evidence_complete": r.get("evidence_complete"),
                        "open": False, "sealed": True, "mode": r.get("mode")})
        return out

    def handle(self, method, parts, body):
        key = (method, "/".join(parts))
        if key == ("POST", "apply"):
            return self.apply(body)                      # manages its own locking: a delayed commit must not block STOP
        if key == ("POST", "stop"):
            return self.stop()
        with LOCK:
            if key == ("GET", "capabilities"):
                return self.capabilities()
            if key == ("GET", "candidates"):
                refs, user = self.all_candidates()
                return {"references": refs, "candidates": user}
            if key == ("POST", "candidates"):
                return self.store_candidate(body)
            if key == ("POST", "validate"):
                c = {k: v for k, v in (body.get("candidate") or {}).items() if not k.startswith("derived")}
                errs = validate(c)
                return {"valid": not errs, "errors": errs, "derived": None if errs else view(c)}
            if key == ("POST", "session/open"):
                return self.open(body)
            if key == ("POST", "session/arm"):
                return self.arm(body)
            if key == ("GET", "state"):
                return self.state()
            if key == ("POST", "restore-baseline"):
                return self.restore()
            if key == ("POST", "fixture/inject"):
                return self.inject(body)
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
        if up.is_file() and os.environ.get("HDNG_WORKBENCH_FIXTURE") != "1":
            # D6: the backend keeps its candidates and runs in this app's folder, not in the user's home folder
            os.environ.setdefault("WORKBENCH_DIR", str(Path(root) / "workbench"))
            _BACKEND["impl"] = ("upstream", importlib.import_module("workbench_http"))
        else:
            _BACKEND["impl"] = ("fixture", FixtureBackend(root))
    return _BACKEND["impl"]


def workbench_api(root, method, parts, body):
    kind, impl = backend(root)
    if kind == "upstream":
        return impl.handle(method, "/api/workbench/" + "/".join(parts), body)       # COORDINATION.md C-1
    try:
        out = dict(impl.handle(method, parts, body))
        out.update(ok=True, mode=impl.MODE, hardware=False)
        scen = (getattr(impl, "s", None) or {}).get("scenario")
        if scen == "label_contradictory" and parts != ["session", "open"]:
            out["hardware"] = True                       # deliberate contract violation (PG-3 test): fixture data claiming hardware
        elif scen == "label_missing" and parts != ["session", "open"]:
            out.pop("mode")                              # deliberate contract violation (PG-3 test): an answer without a mode
        return out
    except Err as e:
        err = {"code": e.code, "message": e.message, "recoverable": e.recoverable}
        if e.field:
            err["field"] = e.field
        return {"ok": False, "mode": impl.MODE, "hardware": False, "error": err, "_status": e.status}


# ---------------------------------------------------------------------------- on-air limits (CF-24)
ONAIR_FILE = Path(__file__).resolve().parent / "onair_limits.json"


def onair_limits():
    return json.loads(ONAIR_FILE.read_text(encoding="utf-8"))


def onair_check(c, bind_s=None):
    """Is this candidate inside the identity safety limits for the real module? Host-side, independent of the backend.
    Returns violations (not allowed on the real module) and notes (allowed only with Joseph's go-ahead). It never blocks
    emulated or fixture use and never enables serial."""
    L = onair_limits()
    v, notes = [], []
    ident = c.get("identity") or {}
    ov = c.get("overrides") or {}
    cid = str(ident.get("id") or "").upper()
    if cid in L["identity"]["blocked"]:
        v.append({"limit": "identity", "text": "identity %s: %s" % (cid, L["identity"]["blocked"][cid])})
    elif cid not in L["identity"]["allowed_first_pass"]:
        v.append({"limit": "identity", "text": "identity %s is not one of the allowed preset identities (%s)" % (cid or "?", ", ".join(L["identity"]["allowed_first_pass"]))})
    if len(cid) == 6 and cid[2:4] != L["identity"]["middle_byte"]:
        v.append({"limit": "middle_byte", "text": "middle identity byte %s: only %s is allowed" % (cid[2:4], L["identity"]["middle_byte"])})
    a0 = str(ident.get("a0") or "55").upper()
    if a0 != L["a0"]:
        v.append({"limit": "a0", "text": "address byte 0 is %s: only %s is allowed" % (a0, L["a0"])})
    if ov.get("crc") is not None:
        v.append({"limit": "crc", "text": "CRC override %s: the CRC must stay automatic" % ov["crc"]})
    hops = ov.get("hops")
    if hops is not None:
        rows = {tuple(CAND.HOP_TABLE[r][i] for i in CAND.ORDERS[o]) for r in range(len(CAND.HOP_TABLE)) for o in range(len(CAND.ORDERS))}
        if tuple(hops) not in rows:
            v.append({"limit": "hops", "text": "hop override %s is not one whole SGF22 table row in one of the four orders%s"
                      % (",".join(str(h) for h in hops), " (channel 28 is the bind channel)" if 28 in hops else "")})
        else:
            notes.append({"limit": "hops", "text": L["hops"]["override_needs_go_ahead"]})
    if bind_s is not None:
        if bind_s > L["bind"]["max_s"]:
            v.append({"limit": "bind", "text": "computer bind of %s s: at most %s s is allowed" % (bind_s, L["bind"]["max_s"])})
        else:
            notes.append({"limit": "bind", "text": L["bind"]["needs_go_ahead"]})
    return {"allowed_on_real_module": not v, "violations": v, "notes": notes, "source": L["source"], "applies_to": "the real module only; emulated and fixture modes accept every valid candidate"}


def onair_api(root, method, parts, body):
    if method == "GET" and parts == ["limits"]:
        return onair_limits()
    if method == "POST" and parts == ["check"]:
        c = body.get("candidate")                         # the full candidate object: candidates live in whichever backend answers /workbench
        if not isinstance(c, dict):
            return {"ok": False, "error": {"code": "SYNTAX", "message": "candidate object required"}, "_status": 400}
        b = body.get("bind_s")
        return onair_check(c, b if isinstance(b, int) else None)
    return {"ok": False, "error": {"code": "NOT_FOUND", "message": "unknown on-air route"}, "_status": 404}


# ---------------------------------------------------------------------------- radio-selected preset campaigns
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
    """Every IDENT record (with the EPOCH receiver number before it) against the reference derivation of `ref` as a preset."""
    import r2_evidence
    records, rejects, trailing = r2_evidence.parse_raw(raw_bytes)
    want_rx = preset_index(ref)
    exp = view(ref, src=want_rx)
    er = exp["ident_record"]
    epochs, idents, last_epoch = [], [], None
    for r in records:
        if r.get("event") == "EPOCH":
            last_epoch = {"epoch": r.get("a"), "rx": r.get("b")}
            epochs.append(last_epoch)
        elif r.get("event") == "IDENT":
            a, b, c = r.get("a"), r.get("b"), r.get("c")
            idents.append({"seq": r.get("seq"), "epoch": last_epoch, "match": a == er["id"] and b == er["crc"] and c == er["hops"],
                           "observed": {"id": "%06X" % a, "crc": "%02X" % b, "hops": [(c >> s) & 255 for s in (24, 16, 8, 0)]}})
    overflow = sum(1 for r in records if r.get("event") == "LOG_OVERFLOW")
    completeness = {"records": len(records), "rejected_lines": len(rejects), "trailing_bytes": len(trailing), "log_overflow_records": overflow,
                    "complete": bool(records) and not rejects and not trailing and not overflow}
    rx_match = [i for i in idents if i["epoch"] and i["epoch"]["rx"] == want_rx]
    target = rx_match or idents
    if not records:
        verdict, basis = "no_log", "the session holds no diagnostic records (empty capture, or logging off with Option 1)"
    elif not idents:
        verdict, basis = "no_ident", "no IDENT record in this recording (no protocol restart was recorded): the identity cannot be checked"
    elif rx_match and any(i["match"] for i in rx_match):
        verdict = "verified"
        basis = "an IDENT record after an EPOCH naming RX%02d equals the reference derivation (id, CRC, hops)" % want_rx
    elif any(i["match"] for i in target):
        # CF-12: several presets share one identity (RX00, RX08, RX09). A matching IDENT proves the identity, not which
        # receiver number ran; only an EPOCH naming the receiver number does. Not counted as done in a campaign.
        verdict = "identity_only"
        basis = ("an IDENT record equals the reference derivation (id, CRC, hops), but no EPOCH in this recording names RX%02d: "
                 "the identity is confirmed, the receiver number is not" % want_rx)
    else:
        verdict, basis = "mismatch", "no IDENT record equals the reference derivation of RX%02d" % want_rx
    if verdict in ("verified", "identity_only") and not completeness["complete"]:
        basis += "; the recording is incomplete (see completeness)"
    return {"verdict": verdict, "basis": basis, "expected": {"id": exp["address"][2:8], "crc": exp["address"][8:10], "hops": exp["hops"], "rx": want_rx},
            "idents": idents, "epochs": epochs[-20:], "completeness": completeness,
            "rule": exp["rule"], "source": "firmware diagnostic log (internal instrumentation, not independent RF observation)"}


def campaign_api(store, method, cid, parts, body):
    coll = store.open(cid)
    refs = {c["candidate_id"]: c for c in reference_candidates()}
    if method == "GET" and not parts:
        return {"queue": _queue(coll), "runs": campaign_runs(coll), "references": list(refs.values()), "transmitter": (coll.meta() or {}).get("transmitter")}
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
        except Exception as exc:          # derived evidence: a failure is reported, never hidden
            analysis = {"error": "%s: %s" % (type(exc).__name__, exc)}
        cand = {k: v for k, v in ref.items() if not k.startswith("derived")}
        smeta = sess.meta() or {}
        rec = {"format": "rc-lab-preset-run/1", "run_type": "radio-selected", "collection": coll.id, "session": sess.id,
               "candidate": cand, "candidate_sha256": sha256_text(canon(cand)), "derived": ref["derived_as_preset"],
               "radio": {"receiver_number": preset_index(ref), "selected_by": "operator at the radio (EdgeTX)"},
               "raw": {"path": os.path.relpath(raw, coll.dir), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)},
               "identity_check": ident, "analysis": analysis,
               "evidence_complete": ident["verdict"] == "verified" and ident["completeness"]["complete"] and "error" not in analysis,
               "analysis_version": {"module": "p51-v13/contributor-r2-run/p51_decide.py", "sha256": hashlib.sha256(Path(p51_decide.__file__).read_bytes()).hexdigest()},
               "transmitter": smeta.get("transmitter"), "session_mode": smeta.get("mode"), "instrument": smeta.get("instrument"), "single_instrument": True,
               "limitations": ["the identity check uses the module's own diagnostic log (internal instrumentation); on-air transmission is not independently observed",
                               "the receiver number was set at the radio by the operator; the EPOCH record is the firmware's statement of which preset ran"],
               "created_utc": utc()}
        with LOCK:
            d = _campaign_dir(coll) / "runs"
            run_id = "PR%03d" % (len(list(d.glob("PR*.json"))) + 1)
            rec["run_id"] = run_id
            text = json.dumps(rec, indent=1, sort_keys=True)
            with open(d / (run_id + ".json"), "x", encoding="utf-8") as out:       # immutable, written once
                out.write(text)
            (d / (run_id + ".sha256")).write_text(sha256_text(text) + "  " + run_id + ".json\n", encoding="utf-8")
            q = _queue(coll)
            for it in q["items"]:
                if it["candidate_id"] == ref["candidate_id"] and it["status"] in ("queued", "active"):
                    if ident["verdict"] == "verified":       # CF-12: identity_only, mismatch, no_ident, no_log leave it to do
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
        obs = {"run_id": parts[1], "kind": kind, "value": str(body.get("value", ""))[:200], "note": str(body.get("note", ""))[:500], "by": "operator", "utc": utc()}
        with open(_campaign_dir(coll) / "observations.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(obs, sort_keys=True) + "\n")
        return {"observation": obs, "run": run["run"]["run_id"]}
    raise ValueError("unknown campaign route")


def campaign_runs(coll):
    out = []
    for f in sorted((_campaign_dir(coll) / "runs").glob("PR*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        out.append({"run_id": r["run_id"], "candidate_id": r["candidate"]["candidate_id"], "label": r["candidate"].get("label"), "session": r["session"],
                    "identity": r["identity_check"]["verdict"], "complete": r.get("evidence_complete"),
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
