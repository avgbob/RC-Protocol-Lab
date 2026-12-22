"""Aircraft-off P51 control experiment over protocol 1 (USBCTL1), via the shared host layer p51ctl_link.

Replaces the P51_CTRL_1 lifecycle (p51-v13/control_experiment.py, kept for provenance; see TAKEOVER-D2).

Sequence (every step journalled; every byte read kept in usb.raw before parsing):
  open (HELLO/CAPS/VERBS) -> STATUS must show option 2, not armed -> operator confirmations P/M/R/F
  -> ARM with a lease covering the run (<= CAPS lm) -> baseline hold -> SET/VALIDATE/APPLY preset
  -> effective confirmed from STATUS (and IDENT record in the log, when the firmware logs) -> capture hold
  -> STOP -> revert confirmed from STATUS -> tail drain -> summary, SHA256SUMS, archive.

Outcomes (not interchangeable): completed | revoked (the radio or a watchdog ended control: a valid observation of
the veto, not a failure of the module) | unconfirmed (apply or revert not confirmed by STATUS) | cancelled | error.
Provenance is SIMULATED for ModelTransport; a real port would be LIVE-UNVALIDATED and is not wired to the GUI.
"""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import p51ctl_link as L

IDENT_FIELD = {0: 0x080014, 1: 0x090013}   # IDENT record value for RX00/RX01 (FIRST_HARDWARE_TEST.md)


def _idents(p_lines):
    out = []
    for line in p_lines:
        f = line.split(",")
        if len(f) > 4 and f[3] == "IDENT":
            out.append(int(f[4]))
    return out


def execute(outdir, transport, *, confirmations, preset=1, baseline_s=1, capture_s=1, provenance="SIMULATED",
            cancel=lambda: False, expect_fw=L.ACCEPTED_FW, legacy_fw=None, arm_without_nonce=False):
    if provenance not in ("SIMULATED", "LIVE-UNVALIDATED"):
        raise ValueError("unknown provenance")
    if not 1 <= baseline_s <= 60 or not 1 <= capture_s <= 60:
        raise ValueError("each phase must be 1..60 seconds")
    missing = [k for k in L.CONFIRMATIONS if not confirmations.get(k)]
    if missing:
        raise L.NotConfirmed("unconfirmed: " + ", ".join(L.CONFIRMATIONS[k] for k in missing))
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=False)
    s = {"format": "p51ctl-experiment/1", "protocol": L.PROTO, "provenance": provenance,
         "confirmations": {k: L.CONFIRMATIONS[k] for k in L.CONFIRMATIONS}, "status": "starting",
         "requested": {"preset": f"RX{preset:02d}", "baseline_seconds": baseline_s, "capture_seconds": capture_s},
         "steps": []}

    def step(name, ok, detail=None):
        s["steps"].append({"step": name, "ok": bool(ok), "detail": detail})
        return ok

    link = None
    try:
        with (outdir / "usb.raw").open("wb") as raw, (outdir / "control.journal").open("w", encoding="ascii") as j:
            link = L.Link(transport, raw_sink=raw, journal=j, expect_fw=expect_fw, legacy_fw=legacy_fw,
                          arm_without_nonce=arm_without_nonce)
            info = link.open()
            s["firmware_identity"] = info["fw"]; s["nonce_verified"] = info["nonce_verified"]
            s["capabilities"] = info["caps"]["raw"] + " · VERBS " + ".".join(info["verbs"])
            st0 = link.status(); s["initial_status"] = st0
            if not step("option 2 at the radio", st0 and st0.get("opt") == 2, st0 and st0.get("opt")):
                s["status"] = "refused_option"; return _finish(outdir, s, link)
            if not step("not already armed", st0 and not st0.get("arm")):
                s["status"] = "refused_armed"; return _finish(outdir, s, link)
            tx = st0["tx"]
            lease = min(info["caps"]["lm"], baseline_s + capture_s + 10)
            a = link.arm("e1", lease, confirmations)
            if not step("ARM", a and a.ok, a and a.code):
                s["status"] = "unconfirmed"; return _finish(outdir, s, link)
            if not link.hold(baseline_s, cancel):
                s["status"] = "cancelled"; return _finish(outdir, s, link)
            mark = len(link.p_lines)
            rec = link.apply_preset(preset); s["apply"] = rec
            if not step("effective configuration confirmed by STATUS", rec["effective_confirmed"], rec.get("status")):
                s["status"] = "revoked" if link.revocations else "unconfirmed"; return _finish(outdir, s, link)
            if not link.hold(capture_s, cancel):
                s["status"] = "cancelled"; return _finish(outdir, s, link)
            s["idents_after_apply"] = _idents(link.p_lines[mark:])
            if link.revocations:
                step("no revocation during capture", False, [r.code for r in link.revocations])
                s["status"] = "revoked"; return _finish(outdir, s, link)
            mark = len(link.p_lines)
            r = link.stop(); step("STOP", r and r.code == "STOPPED", r and r.code)
            link.pump(0.3)
            st = link.status(); s["effective"] = st
            reverted = bool(st and st.get("eff") == tx and st.get("act") == tx and not st.get("arm"))
            step("revert to the radio's preset confirmed by STATUS", reverted, st)
            s["idents_after_stop"] = _idents(link.p_lines[mark:])
            s["status"] = "completed" if reverted else "unconfirmed"
            return _finish(outdir, s, link)
    except L.NotConfirmed:
        raise
    except Exception as exc:
        s["status"] = "error"; s["error"] = f"{type(exc).__name__}: {exc}"
        if link is not None:
            try:
                link.close()
            except Exception as e2:   # keep the first error
                s["close_error"] = f"{type(e2).__name__}: {e2}"
        _write(outdir, s)
        raise


def _finish(outdir, s, link):
    link.close()                                   # STOP while armed or uncertain
    for f in (link.raw_sink, link.journal):        # nothing is written after close: flush before hashing
        f.flush()
    s["revocations"] = [r.code for r in link.revocations]
    s["integrity"] = {"bad_lines": link.bad_lines, "overlong_lines": link.asm.overlong,
                      "partial_tail_bytes": len(link.asm.tail), "log_records": len(link.p_lines),
                      "transport_complete": link.bad_lines == 0 and not link.asm.tail}
    s["next"] = recommend(s)
    return _write(outdir, s)


def recommend(s):
    st = s["status"]
    if st == "completed":
        return {"id": "review_before_hardware", "why": "The protocol-1 lifecycle completed with apply and revert "
                "confirmed by STATUS. This is not hardware evidence; the next step is FIRST_HARDWARE_TEST.md on the "
                "bench, aircraft off.", "automatic_rf": False}
    if st == "revoked":
        return {"id": "inspect_revocation", "why": f"Control was revoked ({', '.join(s.get('revocations') or [])}). "
                "The radio's veto or a watchdog acted; read the journal before repeating.", "automatic_rf": False}
    if st.startswith("refused"):
        return {"id": "set_radio_option_2", "why": "The radio must select option 2, and the module must not be "
                "armed, before control can start.", "automatic_rf": False}
    return {"id": "inspect_capture_integrity", "why": "Apply or revert was not confirmed by STATUS, or the run "
            "ended early. Read control.journal and usb.raw.", "automatic_rf": False}


def _write(outdir, s):
    (outdir / "summary.json").write_text(json.dumps(s, indent=2, default=str) + "\n", encoding="utf-8")
    files = sorted(p for p in outdir.iterdir() if p.is_file())
    manifest = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files)
    (outdir / "SHA256SUMS.txt").write_text(manifest, encoding="ascii")
    archive = outdir.with_suffix(".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(outdir.iterdir()):
            z.write(p, p.name)
    s["archive"] = str(archive)
    s["archive_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    return s


def simulate(outdir, *, confirmations, preset=1, baseline_s=1, capture_s=1, cancel=lambda: False, **model):
    return execute(outdir, L.ModelTransport(**model), confirmations=confirmations, preset=preset,
                   baseline_s=baseline_s, capture_s=capture_s, provenance="SIMULATED", cancel=cancel,
                   legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True)   # the model is the c2 image: it cannot echo a nonce
