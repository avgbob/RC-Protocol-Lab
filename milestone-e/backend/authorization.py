"""Authorization record and the gate in front of the module link (G-5, J-19, J-30).

A real send needs all three, each its own result and its own refusal:
  1. capability     - the candidate is valid for this firmware (candidates.py) and inside the firmware's ceilings,
                      read from the module (CAPS lm, lk, bw);
  2. stage          - the stage policy loaded at start says "inside" (hopdiag-ng/app/stage_policy.py);
  3. authorization  - Joseph's record for this image, this fw= identity and this session names the configuration,
                      by its name in the experiment plan, and allows the bind time.

The record never defines a value: address, hops, digest and expected results come only from the plan (J-23). The code
holds no list: another record or another plan allows other configurations with no code change. Emulation needs no
record and goes through none of this."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "hopdiag-ng/app"))
import stage_policy as SP  # noqa: E402

FORMAT = "rc-lab-authorization/1"
PLAN_FORMATS = ("rc-lab-bench-plan-checks/1", "rc-lab-experiment-plan/1")
# keys that would define a value; a record that carries any of them (outside plan.path/plan.sha256) is refused whole
VALUE_KEYS = {"address", "ad", "hops", "hop", "digest", "dg", "expected", "id", "identity", "a0", "crc", "row", "ord", "order",
              "a1", "a1_count", "flags", "fl", "bind_context", "bd", "src", "values"}
FIRMWARE_BIND_KNOWN_S = 30          # contract draft 2; used only when the image does not report bw (then said so)


class Refused(Exception):
    """A refusal names its kind (firmware_ceiling | stage_policy | session_authorization | record | syntax) and rule."""
    def __init__(self, code, kind, rule, message, status=403):
        super().__init__(message)
        self.code, self.kind, self.rule, self.message, self.status = code, kind, rule, message, status

    def as_error(self):
        return {"code": self.code, "kind": self.kind, "rule": self.rule, "message": self.message, "recoverable": True}


def record_path():
    p = os.environ.get("RC_LAB_AUTHORIZATION")
    return Path(p) if p else None


def _utc(s):
    t = _dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=_dt.timezone.utc)


def _value_keys(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            here = f"{path}.{k}" if path else k
            if here in ("plan.path", "plan.sha256", "session.id", "session.not_after_utc"):   # the record's own structure
                continue
            if k in VALUE_KEYS:
                yield here
            yield from _value_keys(v, here)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _value_keys(v, f"{path}[{i}]")


def load(path=None):
    """The record and its plan, checked as a whole. Raises Refused(kind="record")."""
    path = Path(path) if path else record_path()
    if path is None:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "no-record", "no authorization record is configured (RC_LAB_AUTHORIZATION)")
    try:
        raw = path.read_bytes(); rec = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as e:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "unreadable", f"the authorization record cannot be read: {type(e).__name__}")
    if not isinstance(rec, dict) or rec.get("format") != FORMAT:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "format", f"not a {FORMAT} record")
    for k in ("image_sha256", "fw", "session", "plan", "configurations"):
        if k not in rec:
            raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "missing", f"the record has no '{k}'")
    for k in ("configurations", "presets"):                 # LK-08: names only, as a list of strings
        v = rec.get(k, [])
        if not isinstance(v, list) or not all(isinstance(x, str) and x for x in v):
            raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "unreadable", f"the record's '{k}' must be a list of names from the plan")
    if not isinstance(rec["session"], dict) or not isinstance(rec["plan"], dict) or not isinstance(rec["fw"], str) or not isinstance(rec["image_sha256"], str):
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "unreadable", "the record's session, plan, fw or image_sha256 has the wrong shape")
    bad = sorted(set(_value_keys(rec)))
    if bad:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "defines-values",
                      "the record defines values (" + ", ".join(bad) + "); it may only name configurations from the plan")
    try:
        end = _utc(rec["session"]["not_after_utc"])
    except (KeyError, TypeError, ValueError):
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "session", "the record's session needs an id and not_after_utc")
    if not rec["session"].get("id"):
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "session", "the record's session needs an id")
    b = rec.get("bind_s")
    if b is not None and (isinstance(b, bool) or not isinstance(b, int) or not 1 <= b):
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "bind_s", "the record's bind_s must be a whole number of seconds or null")
    plan, plan_file = load_plan(rec, path)
    known = set(plan.get("configurations") or {}) | set(plan.get("baselines") or {})
    for name in list(rec["configurations"]) + list(rec.get("presets") or []):
        if name not in known:
            raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "unknown-name", f"the record names {name}, which the plan does not have")
    return {"record": rec, "sha256": hashlib.sha256(raw).hexdigest(), "file": path.name, "path": str(path), "plan": plan, "plan_file": str(plan_file),
            "not_after": end, "test": rec.get("test") is True}


def load_plan(rec, path):
    rel = rec["plan"].get("path")
    folder = Path(path).resolve().parent
    if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "plan", "the record's plan path must be relative to the record's folder")
    f = (folder / rel).resolve()
    if folder not in f.parents:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "plan", "the record's plan must be inside the record's folder")
    try:
        data = f.read_bytes()
    except OSError:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "plan", f"the record's plan {rec['plan']['path']} cannot be read")
    if hashlib.sha256(data).hexdigest() != str(rec["plan"].get("sha256", "")).lower():
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "plan-hash", f"the plan {rec['plan']['path']} has another SHA-256 than the record names")
    try:
        plan = json.loads(data.decode("utf-8"))
    except ValueError:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "plan", "the record's plan is not JSON")
    if not isinstance(plan, dict) or plan.get("format") not in PLAN_FORMATS \
            or not all(isinstance(plan.get(k) or {}, dict) for k in ("configurations", "baselines")):
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "plan", "the record's plan is not a known plan format")
    return plan, f


def _use_keys(auth):
    """One record, one session (LK-03): the file's hash, and the record's own session id with its image, so that the same
    record saved again in another layout is still the same record."""
    rec = auth["record"]
    return [auth["sha256"], f"session:{rec['session']['id']}|image:{str(rec['image_sha256']).lower()}"]


AIRCRAFT_STATE = re.compile(r"[a-z][a-z0-9-]{0,31}")


def aircraft_state(auth):
    """The aircraft state the run is authorized for (for example "off"): the record's `aircraft_state`, else the plan's.
    Both given and different: refused. Neither: None (a real port refuses that; see check_before_open)."""
    rec_v, plan_v = auth["record"].get("aircraft_state"), (auth.get("plan") or {}).get("aircraft_state")
    for where, v in (("record", rec_v), ("plan", plan_v)):
        if v is not None and not (isinstance(v, str) and AIRCRAFT_STATE.fullmatch(v)):
            raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "aircraft-state",
                          f"the {where}'s aircraft_state must be a short lower-case word such as \"off\"")
    if rec_v is not None and plan_v is not None and rec_v != plan_v:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "aircraft-state",
                      f"the record says aircraft {rec_v}, the plan says aircraft {plan_v}")
    return rec_v if rec_v is not None else plan_v


def check_live(auth):
    """The record's end time, before every send and before a run starts (LK-02). STOP is never held back by it."""
    if _dt.datetime.now(_dt.timezone.utc) > auth["not_after"]:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "expired", f"the record's session ended at {auth['record']['session']['not_after_utc']}")


def check_before_open(auth, image, uses_file, real_port):
    """Everything that needs no module, before the port is opened (LK-01): the plan's hash again, the end time, a test
    record only with the emulated module, a second use, and the image's SHA-256. Only the fw= identity needs the HELLO."""
    load_plan(auth["record"], auth["path"])            # the plan's hash again at every session open (0018, point 5)
    check_live(auth)
    if auth["test"] and real_port:
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "real-port", "a record marked test opens the virtual port only, never a real port")
    if real_port and aircraft_state(auth) is None:   # never assumed: the record or the plan states it
        raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "aircraft-state",
                      "the record states no aircraft state (aircraft_state, in the record or its plan); a real port is refused without one")
    used = {}
    try:
        used = json.loads(Path(uses_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    for k in _use_keys(auth):
        if k in used:
            raise Refused("HARDWARE_NOT_AUTHORIZED", "record", "second-use", f"this record was already used for session {used[k]['session']}")
    rec = auth["record"]
    if image is None or str(image).lower() != str(rec["image_sha256"]).lower():
        raise Refused("FW_MISMATCH", "session_authorization", "image", "the image's SHA-256 differs from the record's")


def check_open(auth, image, fw, uses_file, real_port):
    """All of it: before the open, then the fw= identity the module reported."""
    check_before_open(auth, image, uses_file, real_port)
    check_identity(auth, image, fw)


def mark_used(auth, uses_file, session_id):
    used = {}
    try:
        used = json.loads(Path(uses_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    entry = {"session": session_id, "record_session": auth["record"]["session"]["id"],
             "utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    for k in _use_keys(auth):
        used[k] = entry
    Path(uses_file).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(uses_file).with_suffix(".tmp"); tmp.write_bytes(json.dumps(used, indent=1).encode("utf-8")); os.replace(tmp, uses_file)


def check_identity(auth, image, fw):
    rec = auth["record"]
    if fw != rec["fw"]:
        raise Refused("FW_MISMATCH", "session_authorization", "fw", f"the module reports fw={fw}; the record is for fw={rec['fw']}")
    if image is not None and str(image).lower() != str(rec["image_sha256"]).lower():
        raise Refused("FW_MISMATCH", "session_authorization", "image", "the image's SHA-256 differs from the record's")


def ceilings(caps):
    """Firmware ceilings, read from the module. bw is absent on older images: then 30 s is known, not read."""
    out = {"lease_s": {"value": int(caps["lm"]) if caps.get("lm") else None, "source": "CAPS lm" if caps.get("lm") else "not reported"},
           "watchdog_ms": {"value": int(caps["lk"]) if caps.get("lk") else None, "source": "CAPS lk" if caps.get("lk") else "not reported"}}
    out["bind_s"] = ({"value": int(caps["bw"]), "source": "CAPS bw"} if caps.get("bw") else
                     {"value": FIRMWARE_BIND_KNOWN_S, "source": "known from the contract, not read: this image reports no bw"})
    return out


def lease_ceiling(caps):
    """The longest lease the firmware takes, from CAPS lm; 120 s from the contract when the image reports none."""
    c = ceilings(caps)["lease_s"]
    return (c["value"], c["source"]) if c["value"] else (120, "known from the contract, not read: this image reports no lm")


def configuration_name(plan, names, derived):
    """The name of the plan configuration (among `names`) whose address, hops and digest equal what would be sent."""
    for n in names:
        v = (plan.get("configurations") or {}).get(n) or (plan.get("baselines") or {}).get(n)
        if isinstance(v, dict) and str(v.get("address", "")).upper() == derived["address"].upper() and list(v.get("hops") or []) == list(derived["hops"]) \
                and str(v.get("digest", "")).upper() == derived["expected_digest"].upper():
            return n
    return None


def check_request(auth, caps, candidate, derived, bind_s):
    """Before the first line of a request goes to the module (and again before APPLY and before a run). Returns the
    configuration's name and the stage result; raises Refused with its kind and rule."""
    check_live(auth)
    if bind_s is not None and (isinstance(bind_s, bool) or not isinstance(bind_s, int)):
        raise Refused("SYNTAX", "syntax", "bind_s", "bind_s must be a whole number of seconds", status=400)
    ceil = ceilings(caps)
    if bind_s is not None and not 1 <= bind_s <= ceil["bind_s"]["value"]:
        raise Refused("BIND_OVER_CEILING", "firmware_ceiling", "bw",
                      f"a computer bind of {bind_s} s is outside the firmware's 1 to {ceil['bind_s']['value']} s ({ceil['bind_s']['source']})")
    rec = auth["record"]
    name = configuration_name(auth["plan"], list(rec["configurations"]) + list(rec.get("presets") or []), derived)
    if name is None:
        raise Refused("CONFIGURATION_NOT_AUTHORIZED", "session_authorization", "configurations",
                      "what would be sent (address, hops, digest) is none of the configurations the record names: "
                      + ", ".join(list(rec["configurations"]) + list(rec.get("presets") or [])))
    if bind_s is not None:
        if rec.get("bind_s") is None:
            raise Refused("BIND_NOT_AUTHORIZED", "session_authorization", "bind_s", "the record allows no computer bind")
        if bind_s > rec["bind_s"]:
            raise Refused("BIND_NOT_AUTHORIZED", "session_authorization", "bind_s", f"the record allows a computer bind of at most {rec['bind_s']} s")
    st = SP.check(candidate, sys.modules.get("candidates") or __import__("candidates"), bind_s)["stage"]
    if not st.get("checked"):
        raise Refused("STAGE_NOT_CHECKED", "stage_policy", "not_checked", "no stage policy is loaded, so the stage was not checked: " + str(st.get("status", "")))
    if st["result"] != "inside":
        rules = [r["rule"] for r in st["outside"]]
        raise Refused("OUTSIDE_STAGE", "stage_policy", ",".join(rules),
                      f"outside {st['stage']} by " + "; ".join(f"{r['rule']}: {r['text']}" for r in st["outside"]))
    return {"configuration": name, "stage": {k: st.get(k) for k in ("stage", "version", "policy_sha256", "result")}}
