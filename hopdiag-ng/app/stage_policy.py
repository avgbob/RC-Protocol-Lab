"""Capability and stage: two separate results for a candidate (STAGE_POLICY_FORMAT.md).

Capability comes only from candidates.py (and, in the backend, the firmware's CAPS). The stage result comes only from a
policy file given at start; this module knows four rule kinds and no value. Without a policy the stage result is
"not_checked". Neither result refuses, hides or changes a candidate, and neither authorizes anything."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE / "stage_policy.example.json"
FORMAT = "rc-lab-stage-policy/1"
PLAN_FORMATS = ("rc-lab-bench-plan-checks/1", "rc-lab-experiment-plan/1")
KINDS = ("in", "at_most", "selected_configuration", "always")
FIELDS = ("identity.id", "identity.a0", "overrides.crc", "overrides.row", "overrides.order", "overrides.hops",
          "bind.a1_count", "address", "hops", "digest", "bind_s")
EFFECTS = ("outside", "note")

_STATE = {"path": None, "mtime": None, "policy": None, "error": None}


class PolicyError(Exception):
    pass


def configure(path):
    """Set the policy path once at start: None (no policy), "example", or a file path."""
    _STATE.update(path=None if path in (None, "") else (EXAMPLE if path == "example" else Path(path)), mtime=None, policy=None, error=None)


def configure_from_env():
    configure(os.environ.get("HDNG_STAGE_POLICY"))


def _validate(p, base):
    if not isinstance(p, dict) or p.get("format") != FORMAT:
        raise PolicyError(f"not a {FORMAT} file")
    for k in ("stage", "version", "rules"):
        if k not in p:
            raise PolicyError(f"missing '{k}'")
    plan = None
    if p.get("plan"):
        f = (base / p["plan"]["path"]).resolve()
        p["_plan_file"] = str(f)
        data = f.read_bytes()
        if hashlib.sha256(data).hexdigest() != str(p["plan"].get("sha256", "")).lower():
            raise PolicyError(f"plan {p['plan']['path']}: SHA-256 differs from the policy's")
        plan = json.loads(data)
        if plan.get("format") not in PLAN_FORMATS or not isinstance(plan.get("configurations"), dict):
            raise PolicyError(f"plan {p['plan']['path']}: not a known plan format")
    selected = {}
    for name in p.get("configurations") or []:
        if not plan or name not in plan["configurations"]:
            raise PolicyError(f"configuration {name} is not defined in the plan")
        selected[name] = plan["configurations"][name]
    for r in p["rules"]:
        rid = r.get("id", "?")
        if r.get("kind") not in KINDS:
            raise PolicyError(f"rule {rid}: unknown kind {r.get('kind')!r}")
        if r.get("effect") not in EFFECTS:
            raise PolicyError(f"rule {rid}: effect must be one of {EFFECTS}")
        for fld in ([r["field"]] if "field" in r else []) + list(r.get("fields") or []) + ([r["when"]["set"]] if r.get("when") else []):
            if fld not in FIELDS:
                raise PolicyError(f"rule {rid}: unknown field {fld!r}")
        if r["kind"] == "in" and not isinstance(r.get("values"), list):
            raise PolicyError(f"rule {rid}: 'in' needs a list of values")
        if r["kind"] == "at_most" and not isinstance(r.get("value"), (int, float)):
            raise PolicyError(f"rule {rid}: 'at_most' needs a number")
        if r["kind"] == "selected_configuration" and (not r.get("fields") or not selected):
            raise PolicyError(f"rule {rid}: needs fields and selected configurations")
    return {**p, "_selected": selected}


def policy():
    """The loaded policy, re-read when its file changes. None when no policy is configured or it can't be loaded."""
    path = _STATE["path"]
    if path is None:
        return None
    try:
        m = path.stat().st_mtime
        if _STATE["mtime"] != m:
            raw = path.read_bytes()
            pol = _validate(json.loads(raw.decode("utf-8")), path.parent)
            pol["_sha256"] = hashlib.sha256(raw).hexdigest(); pol["_file"] = path.name
            _STATE.update(policy=pol, mtime=m, error=None)
        pol = _STATE["policy"]
        if pol.get("_plan_file"):                        # the plan is checked on every use, not only when the policy changes
            if hashlib.sha256(Path(pol["_plan_file"]).read_bytes()).hexdigest() != str(pol["plan"]["sha256"]).lower():
                raise PolicyError(f"plan {pol['plan']['path']}: changed since the policy was loaded (SHA-256 differs)")
    except (OSError, ValueError, KeyError, PolicyError) as e:
        _STATE.update(policy=None, mtime=None, error=f"{path.name}: {e}")
    return _STATE["policy"]


def status():
    p = policy()
    if p is None:
        return {"loaded": False, "error": _STATE["error"],
                "text": "No stage policy loaded: stage results are not checked." if not _STATE["error"] else
                        "The stage policy could not be loaded (" + _STATE["error"] + "): stage results are not checked."}
    return {"loaded": True, "stage": p["stage"], "version": p["version"], "example": bool(p.get("example")),
            "file": p["_file"], "sha256": p["_sha256"], "plan_sha256": (p.get("plan") or {}).get("sha256"),
            "description": p.get("description", ""), "configurations": list(p["_selected"]),
            "rules": [{k: r.get(k) for k in ("id", "kind", "effect", "text", "basis", "lifted_by")} for r in p["rules"]]}


def _value(ctx, fld):
    cur = ctx
    for part in fld.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


def _norm(v):
    return v.upper() if isinstance(v, str) else v


def stage_result(candidate, derived, bind_s=None):
    p = policy()
    if p is None:
        return {"checked": False, "result": "not_checked", "outside": [], "notes": [], "status": status()["text"]}
    ctx = {"identity": candidate.get("identity") or {}, "overrides": candidate.get("overrides") or {},
           "bind": candidate.get("bind") or {}, "bind_s": bind_s,
           "address": (derived or {}).get("address"), "hops": (derived or {}).get("hops"), "digest": (derived or {}).get("expected_digest")}
    outside, notes = [], []
    for r in p["rules"]:
        w = r.get("when")
        if w and _value(ctx, w["set"]) in (None, "", []):
            continue
        k = r["kind"]
        if k == "in":
            hit = _norm(_value(ctx, r["field"])) not in [_norm(x) for x in r["values"]]
        elif k == "at_most":
            v = _value(ctx, r["field"])
            hit = v is not None and v > r["value"]
        elif k == "selected_configuration":
            hit = not any(all(_norm(_value(ctx, f)) == _norm(cfg.get(f)) for f in r["fields"]) for cfg in p["_selected"].values())
        else:
            hit = True
        if hit:
            (outside if r["effect"] == "outside" else notes).append(
                {"rule": r["id"], "text": r.get("text", ""), "basis": r.get("basis", ""), "lifted_by": r.get("lifted_by", "")})
    return {"checked": True, "stage": p["stage"], "version": p["version"], "example": bool(p.get("example")), "policy_sha256": p["_sha256"],
            "bind_s": bind_s, "result": "outside" if outside else "inside", "outside": outside, "notes": notes}


def check(candidate, cand_module, bind_s=None):
    """Both results. cand_module is milestone-e/backend/candidates.py."""
    c = {k: v for k, v in candidate.items() if not k.startswith("derived")}
    errs = cand_module.validate(c)
    derived = None if errs else cand_module.derived(c)
    return {"capability": {"valid": not errs, "errors": errs, "source": "candidates.py"},
            "stage": stage_result(c, derived, bind_s) if not errs else
            {"checked": False, "result": "not_checked", "outside": [], "notes": [], "status": "not a valid candidate"}}
