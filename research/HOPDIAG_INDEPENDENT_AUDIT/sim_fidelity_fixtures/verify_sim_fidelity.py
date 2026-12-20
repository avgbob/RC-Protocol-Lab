#!/usr/bin/env python3
"""HOPDIAG-NG simulation-to-hardware fidelity audit: reproducible verifier (Python 3 standard library only).

Modes
  python3 verify_sim_fidelity.py                      self-contained checks on the fixtures only
  python3 verify_sim_fidelity.py --rcpl ROOT          + citation check, corpus SHA-256 check, recorded-data replay of the
                                                        hardware corpora and live probes against an RC-Protocol-Lab tree
                                                        at the audited commit (ROOT = checkout or git-archive extract)
  add --perturb                                       also re-run perturbation_probe.py (slow, ~5-10 min) and compare
                                                        it with fixtures/perturbation_probe_recorded.json

Writes results/sim_fidelity_probe_results.json (no wall-clock values) and prints its digest; two runs must print the
same digest. Nothing in ROOT is written; no serial port, firmware or radio is touched.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")
AUDITED_SHA = "56f2b5cae09cd3f99470af8f248977223683db8e"


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_text(p):
    if p.endswith(".gz"):
        with gzip.open(p, "rt", encoding="utf-8", errors="replace") as f:
            return f.read()
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


# ---------------------------------------------------------------------------------------------- self-contained
def self_checks():
    out = {}
    fx = sorted(n for n in os.listdir(FIX) if n.endswith((".json", ".txt")))
    out["fixture_sha256"] = {n: sha256_file(os.path.join(FIX, n)) for n in fx}
    reg = load("register_snapshot.json")
    probs = []
    for e in reg["defects"]:
        for k in ("id", "priority", "areas", "citations", "acceptance_test", "pass_criterion", "epistemic"):
            if not e.get(k):
                probs.append("%s missing %s" % (e.get("id"), k))
        for c in e["citations"]:
            if not (isinstance(c["start"], int) and isinstance(c["end"], int) and 1 <= c["start"] <= c["end"]):
                probs.append("%s bad range %s" % (e["id"], c))
    out["register_well_formed"] = {"defects": len(reg["defects"]), "problems": probs, "pass": not probs}
    m = load("hardware_metrics_expected.json")
    hw = m["hardware-validated"]
    sim = m["emulator/simulated"]["irx4_pysim"]
    base = hw["sonoff_passive_live_baseline_rssiscan_tx_off"]
    sb = sim["baseline_rssiscan_tx_off"]
    out["empirical_comparison"] = {
        "ambient_busy_channels_ge_5pct": {"hardware": base["channels_busy_ge_5pct"], "pysim": sb["channels_busy_ge_5pct"],
                                          "rule": "FAIL (simulator unrealistically clean) when pysim < hardware/4",
                                          "verdict": "FAIL" if sb["channels_busy_ge_5pct"] < base["channels_busy_ge_5pct"] / 4 else "PASS"},
        "ambient_median_max_dbm": {"hardware": base["max_dbm_median"], "pysim": sb["max_dbm_median"],
                                   "rule": "FAIL when |difference| > 20 dB",
                                   "verdict": "FAIL" if abs(base["max_dbm_median"] - sb["max_dbm_median"]) > 20 else "PASS"},
        "framed_crc_bad_fraction": {"hardware": round(hw["sonoff_flight_ch27_framed"]["rx_crc_bad"] /
                                                      (hw["sonoff_flight_ch27_framed"]["rx_ok"] + hw["sonoff_flight_ch27_framed"]["rx_crc_bad"]), 4),
                                    "pysim": 0.0, "rule": "FAIL when the simulator has no CRC failures and hardware has > 0.5%",
                                    "verdict": "FAIL"},
    }
    return out


# ---------------------------------------------------------------------------------------------- with --rcpl
def check_citations(root):
    cit = load("citations.json")
    bad = []
    for c in cit:
        p = os.path.join(root, c["path"])
        if not os.path.exists(p):
            bad.append([c["id"], c["path"], "missing"])
            continue
        lines = read_text(p).split("\n")
        if lines and lines[-1] == "":
            lines = lines[:-1]
        if len(lines) < c["end"]:
            bad.append([c["id"], c["path"], "only %d lines" % len(lines)])
        elif c.get("must_contain") and not any(c["must_contain"] in l for l in lines[c["start"] - 1:c["end"]]):
            bad.append([c["id"], c["path"], "token not in range"])
    return {"checked": len(cit), "bad": bad, "pass": not bad}


def check_corpora(root):
    man = load("corpus_manifest.json")
    bad = [k for k, v in man.items() if not os.path.exists(os.path.join(root, v["path"])) or
           sha256_file(os.path.join(root, v["path"])) != v["sha256"]]
    return {"files": len(man), "mismatch": bad, "pass": not bad}


def replay_metrics(root):
    sys.path.insert(0, HERE)
    import measure_corpora as M  # noqa: PLC0415
    got = json.loads(json.dumps(M.measure(root), sort_keys=True))
    want = load("hardware_metrics_expected.json")
    return {"equal_to_fixture": got == want, "pass": got == want}


def _paths(root):
    h = os.path.join(root, "hopdiag-ng")
    for p in ("host/irx4", "host/passive", "host/hdcoll", "host", "sim"):
        q = os.path.join(h, p)
        if q not in sys.path:
            sys.path.insert(0, q)


def probe_sim01(root):
    _paths(root)
    import demo_worlds as dw  # noqa: PLC0415
    import instrument as IN  # noqa: PLC0415
    import link as L  # noqa: PLC0415
    import pysim  # noqa: PLC0415

    class NonVirtual:
        """the simulator seen the way a real serial port is: no clock reports, virtual=False"""
        virtual = False

        def __init__(self, sim):
            self.sim = sim

        def write(self, b):
            self.sim.write(b)

        def readline(self, timeout):
            l = self.sim.readline(timeout)
            return None if (l is None or l.startswith("#tick")) else l

        def close(self):
            pass

    req = load("sim01_requests.json")
    res = {}
    for label, wrap in (("virtual_control", False), ("non_virtual", True)):
        sim = pysim.PySim(dw.DemoWorld(name="v", seed=11))
        t = NonVirtual(sim) if wrap else sim
        inst = IN.Irx4Instrument(L.Link(t))
        row = {}
        for r in req:
            a = inst.acquire(dict(r))
            row[r["kind"]] = {"outcome": a["outcome"], "lines": len(a["lines"]),
                              "data_lines": sum(1 for l in a["lines"] if l.startswith(("@rssi", "@burst"))),
                              "end_seen": any(l.startswith("@end") for l in a["lines"])}
        res[label] = row
    nv = res["non_virtual"]
    fixed = nv["rssiscan"]["data_lines"] >= 4 and nv["rssiscan"]["end_seen"] and nv["rssitrace"]["end_seen"]
    return {"results": res, "defect_reproduced": not fixed, "pass": fixed,
            "rule": "PASS when the non-virtual rssiscan holds >= 4 @rssi lines and @end, and rssitrace holds @end"}


def probe_sim02(root):
    _paths(root)
    import demo_worlds as dw  # noqa: PLC0415
    import link as L  # noqa: PLC0415
    import pysim  # noqa: PLC0415
    lk = L.Link(pysim.PySim(dw.DemoWorld(name="v", seed=11)))
    info = lk.cmd("info")
    kv = dict(x.split("=", 1) for x in info.split()[1:] if "=" in x)
    src = read_text(os.path.join(root, "hopdiag-ng/firmware/irx4_rx/sim/hdrx_sim.c")).split("\n")
    sim_c_drops_const_zero = any("hal_out_drops" in l and "return 0" in l for l in src[330:340])
    ino = read_text(os.path.join(root, "hopdiag-ng/firmware/irx4_rx/irx4_rx.ino")).split("\n")
    fw_drops_without_host = "!Serial" in ino[88]
    host_reads_counters = False
    for dp, _dn, fns in os.walk(os.path.join(root, "hopdiag-ng/host")):
        if "tests" in dp or "third_party" in dp:
            continue
        for fn in fns:
            if fn.endswith(".py") and fn != "pysim.py":
                t = read_text(os.path.join(dp, fn))
                if '"usbdrop"' in t or "'usbdrop'" in t:
                    host_reads_counters = True
    ok = (not sim_c_drops_const_zero) and host_reads_counters
    return {"pysim_info_usbdrop": kv.get("usbdrop"), "hdrx_sim_drops_constant_zero": sim_c_drops_const_zero,
            "firmware_drops_lines_without_host": fw_drops_without_host, "host_reads_usbdrop": host_reads_counters,
            "pass": ok, "rule": "PASS when a simulator can report non-zero drops and the host reads usbdrop"}


def probe_sim12(root):
    _paths(root)
    import capture_check as CC  # noqa: PLC0415
    h = os.path.join(root, "hopdiag-ng/tests/fixtures")
    cases = {"sonoff_framed_rx": os.path.join(h, "sonoff_f35_stock_flight_ch27_20261218/capture_sanitized.txt"),
             "sonoff_bench_raw_single_channel": os.path.join(h, "manual_auto_scan_01_subset/ch52_sync_e7e7e7e7.log")}
    out = {}
    for k, p in cases.items():
        t = read_text(p)
        s = CC.summarise(t)
        row = {"format": s.get("format"), "packets": s.get("packets"),
               "positive_intervals": sum(1 for f in s["frames"] if isinstance(f.get("dt"), (int, float)) and f["dt"] > 0)}
        for st in ("tx_alone", "link_rest", "rx_alone"):
            r = CC.check(t, st)
            row[st] = {"verdict": r["verdict"], "reasons": r["reasons"], "repeat": r["repeat"]}
        out[k] = row
    fr = out["sonoff_framed_rx"]["tx_alone"]["verdict"]
    lr = out["sonoff_bench_raw_single_channel"]["link_rest"]
    ok = fr not in ("not_capture", "insufficient") and not lr["repeat"]
    return {"results": out, "pass": ok,
            "rule": "PASS when the framed capture is not rejected and single-channel link_rest does not ask for a repeat"}


def probe_sim13(root):
    _paths(root)
    import link as L  # noqa: PLC0415
    try:
        L.check_command("preset dsmbind")
        return {"host_accepts_preset_dsmbind": True, "pass": True}
    except Exception as e:  # noqa: BLE001
        return {"host_accepts_preset_dsmbind": False, "error_type": type(e).__name__, "pass": False}


def perturbation(root, rerun):
    rec = load("perturbation_probe_recorded.json")
    out = {"recorded_sha256": sha256_file(os.path.join(FIX, "perturbation_probe_recorded.json")), "recorded": rec}
    if rerun:
        sys.path.insert(0, HERE)
        import perturbation_probe as PP  # noqa: PLC0415
        got = json.loads(json.dumps(PP.main(root), sort_keys=True))
        out["rerun_equal_to_recorded"] = got == rec
    return out


def main(argv):
    root = None
    if "--rcpl" in argv:
        root = os.path.abspath(argv[argv.index("--rcpl") + 1])
    res = {"audited_sha": AUDITED_SHA, "mode": "with-rcpl" if root else "self-contained",
           "epistemic_labels": {"self_checks": "recorded-data replay (fixtures)", "replay": "recorded-data replay",
                                "SIM01": "emulator/simulated", "SIM02": "source-derived + emulator/simulated",
                                "SIM12": "recorded-data replay", "SIM13": "source-derived",
                                "perturbation": "emulator/simulated (hardware-parameterised)"},
           "self_checks": self_checks()}
    if root:
        res["citations"] = check_citations(root)
        res["corpora"] = check_corpora(root)
        res["replay"] = replay_metrics(root)
        res["probes"] = {"SIM01": probe_sim01(root), "SIM02": probe_sim02(root), "SIM12": probe_sim12(root),
                         "SIM13": probe_sim13(root)}
        res["perturbation"] = perturbation(root, "--perturb" in argv)
    body = json.dumps(res, sort_keys=True, separators=(",", ":"))
    res["digest_sha256"] = hashlib.sha256(body.encode()).hexdigest()
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "sim_fidelity_probe_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, sort_keys=True)
        f.write("\n")
    summ = {"mode": res["mode"], "digest": res["digest_sha256"]}
    if root:
        summ.update({"citations_pass": res["citations"]["pass"], "corpora_pass": res["corpora"]["pass"],
                     "replay_equal": res["replay"]["pass"],
                     "probes": {k: ("PASS" if v["pass"] else "FAIL") for k, v in res["probes"].items()}})
    print(json.dumps(summ, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
