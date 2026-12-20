"""PROVISIONAL reconciliation of the stored capture format (hdng-session/1) with Grok's proposed observation envelope
(hdng-observation/1, docs/contract/proposed_grok_f642a18/). READ-SIDE ONLY: stored captures are not changed; this
module projects them into the proposed envelope so both can be compared and tested before any schema is adopted.

Deviations from the proposal, each needed to keep a distinction the proposal would lose (see
docs/contract/INSTRUMENT_CONTRACT_RECONCILIATION.md):
  * data_level gains "post_sync_bytes": the IRX4 and MPM-v2 `@raw` lines are the bytes AFTER the radio matched a sync
    word, not raw air bits (the sync, and everything before it, is not in them).
  * clock_domain_id gains "sim_device_us" (the simulator's model clock) and "replayed:<domain>" is expressed by keeping
    the original instrument's domain and provenance RECORDED.
  * outcome keeps the native value in `outcome_native`; "corpus_gap" (the recording does not hold this step) and
    "device_error" are projected as themselves (deviations added to the proposed enum), never as "no_response".
"""
from __future__ import annotations

import hashlib
import os
import re

ENVELOPE = "hdng-observation/1+hdng-ng-deviations/1"

# native outcome -> proposed outcome (the proposed vocabulary splits "completed" by whether anything was received)
OUTCOME = {"refused": "instrument_limit", "host_refused": "guard_refused", "no_response": "no_response",
           "device_error": "device_error", "corpus_gap": "corpus_gap"}
# P1-2 (Grok roadmap delta audit 8ddbc95): every native outcome keeps a distinct projected value. corpus_gap (the
# recording does not hold this step) and device_error (the instrument reported an error) are added to the proposed
# outcome enum as deviations instead of being flattened into no_response (the device did not answer).
DEVIATION_OUTCOMES = ("corpus_gap", "device_error")
# operator phases: native -> proposed example vocabulary (the native names are kept; this is for comparison only)
PHASE = {"tx_off": "rf_quiet", "tx_on": "tx_only", "startup": "power_on", "rx_only": "rx_only",
         "link_rest": "bound_idle", "link_settle": "bound_idle", "link": "bound_idle"}
CLOCK = {"irx4": "stm32_micros_polled", "mpmv2": "cc2652_rf_timer_1us", "sim": "sim_device_us",
         "import": "tool_delta_us", "replay": "cc2652_rf_timer_1us"}
PROV = {"LIVE-VALIDATED": "HARDWARE-VALIDATED"}      # the reserved native spelling (never written so far)
CHIP = {"cc2500": "cc2500", "nrf24": "nrf24", "a7105": "a7105", "cyrf6936": "cyrf6936"}

R_RAW = re.compile(r"^@raw (\d+) (\d+) ([0-9a-fA-F]*)(.*)$")
R_RX = re.compile(r"^@rx (\d+) (\d+) ([0-9a-fA-F]*)(.*)$")
R_RSSI = re.compile(r"^@rssi (\d+) ([\d.]+) busy=(\d+)/(\d+) max=(-?[\d.]+)")
R_BURST = re.compile(r"^@burst (\d+) (\d+) max=(-?[\d.]+)")
R_PKT = re.compile(r"^@pkt (\S+) (\S+) ([0-9a-fA-F]*) line=(\d+)(.*)$")


def phase_proposed(native):
    if native and native.startswith("link_"):
        return "control_step" if native not in PHASE else PHASE[native]
    return PHASE.get(native, native)


def _kv(rest):
    return dict(x.split("=", 1) for x in rest.split() if "=" in x)


def envelope(session, cid):
    """one stored capture -> the proposed envelope (plus documented deviations)"""
    rec, lines = session.capture(cid)
    meta = session.meta()
    mode = rec.get("instrument_kind") or meta.get("mode")
    prov = PROV.get(rec.get("provenance"), rec.get("provenance"))
    if not prov or prov == "UNKNOWN":
        prov = {"sim": "SIMULATED", "replay": "RECORDED", "import": "RECORDED", "irx4": "LIVE-UNVALIDATED",
                "mpmv2": "LIVE-UNVALIDATED"}.get(mode, "RECORDED")
    if mode == "mpmv2" and (meta.get("instrument_identity") or {}).get("simulated"):
        prov = "SIMULATED"
    if mode == "import" and (meta.get("instrument") or {}).get("declared_provenance") == "SIMULATED":
        prov = "SIMULATED"
    clock = CLOCK.get(mode, "host_monotonic_ns")
    if mode == "replay":                         # the recordings were made by the MPM-v2 bench
        prov = "RECORDED"
    raw = os.path.join(session.dir, "captures", cid + ".lines")
    sha = hashlib.sha256(open(raw, "rb").read()).hexdigest() if os.path.exists(raw) else "0" * 64
    out = []
    resets = 0
    for i, l in enumerate(lines, 1):
        m = R_RAW.match(l)
        if m:
            kv = _kv(m.group(4))
            out.append({"record_type": "raw_frame", "device_t_us_unwrapped": int(m.group(1)), "ch": int(m.group(2)),
                        "data_hex": m.group(3), "data_level": "post_sync_bytes", "source_line": i,
                        "level_dbm": float(kv["rssi"]) if "rssi" in kv else None,
                        "level_uncalibrated": float(kv["lvl"]) if "lvl" in kv else None})
            continue
        m = R_RX.match(l)
        if m:
            kv = _kv(m.group(4))
            out.append({"record_type": "payload_frame", "device_t_us_unwrapped": int(m.group(1)), "ch": int(m.group(2)),
                        "data_hex": m.group(3), "data_level": "payload_bytes", "crc_ok": kv.get("crc") == "ok",
                        "level_dbm": float(kv["rssi"]) if "rssi" in kv else None, "source_line": i})
            continue
        m = R_RSSI.match(l)
        if m:
            out.append({"record_type": "rssi_bin", "ch": int(m.group(1)), "freq_mhz": float(m.group(2)),
                        "busy_fraction": int(m.group(3)) / max(1, int(m.group(4))), "level_dbm": float(m.group(5)), "source_line": i})
            continue
        m = R_BURST.match(l)
        if m:
            out.append({"record_type": "rssi_burst", "device_t_us_unwrapped": int(m.group(1)), "duration_us": int(m.group(2)),
                        "level_dbm": float(m.group(3)), "source_line": i})
            continue
        m = R_PKT.match(l)
        if m:
            t, ch = m.group(1), m.group(2)
            kv = _kv(m.group(5))
            out.append({"record_type": "payload_frame", "data_hex": m.group(3), "data_level": "payload_bytes",
                        "dt_us": int(t[1:]) if t.startswith("+") else None,
                        "device_t_us_unwrapped": int(t) if t.isdigit() else None,
                        "ch": int(ch) if ch.isdigit() else None, "source_line": int(m.group(4)),
                        "level_dbm": float(kv["rssi"]) if "rssi" in kv else None})
            continue
        if l.startswith("# mpm-v2 bench ready") or l.startswith("# hdng-rx ready"):
            resets += 1
    native = rec.get("outcome") or "completed"
    oc = OUTCOME.get(native) or ("ok" if out else "empty_quiet")
    if resets and native != "completed":
        oc = "device_reset"
    return {"format": ENVELOPE, "capture_id": cid, "raw_artifact_sha256": sha,
            "instrument_id": rec.get("instrument") or mode or "unknown", "chip_id": CHIP.get(rec.get("chip")),
            "provenance": prov, "outcome": oc, "outcome_native": native,
            "outcome_note": rec.get("note") or (None if oc == "ok" else "native outcome %s; no note recorded by the instrument" % native),
            "clock_domain_id": clock, "device_resets_seen": resets, "phase_native": rec.get("phase"),
            "phase_proposed": phase_proposed(rec.get("phase")), "records": out}


def proposed_schema_with_deviations(schema):
    """the proposed envelope schema widened by exactly the documented deviations (for validation in tests)"""
    import copy  # noqa: PLC0415
    s = copy.deepcopy(schema)
    s["properties"]["format"] = {"enum": ["hdng-observation/1", ENVELOPE]}
    s["properties"]["clock_domain_id"]["enum"] = s["properties"]["clock_domain_id"]["enum"] + ["sim_device_us"]
    rec = s["$defs"]["ObservationRecord"]["properties"]
    rec["data_level"]["enum"] = rec["data_level"]["enum"] + ["post_sync_bytes"]
    s["properties"]["outcome"]["enum"] = s["properties"]["outcome"]["enum"] + list(DEVIATION_OUTCOMES)
    return s
