#!/usr/bin/env python3
"""Regenerate every machine-readable result of the R2 investigation and the reproducibility manifest.

    python3 run_all.py            (from p51-v13/r2-research; ~2 minutes; needs g++)

Writes results/: evidence_<capture>.json, phase_scan.json, sweep.json, flight_predict.json, trace_paths.json,
summary.json and MANIFEST.json (SHA-256 of every input: evidence files, firmware sources, ELF, scripts)."""
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
P51 = HERE.parent
OUT = HERE / "results"
sys.path[:0] = [str(HERE), str(HERE / "harness")]
import r2_evidence as ev  # noqa: E402

FRAME_P = 6999.5
WINDOW = (1650, 5250)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rayleigh(rows, P):
    c = s = 0.0
    n = 0
    for t, w in rows:
        if w:
            ph = 2 * math.pi * (t % P) / P
            c += math.cos(ph); s += math.sin(ph); n += 1
    return (c * c + s * s) / n


def phase_scan(d):
    att = [a for a in d["_attempt_list"] if ev.label(a)]
    t0 = att[0]["send_tick"]
    rows = [(a["send_tick"] - t0, ev.label(a) == "DONE-200") for a in att]
    peaks, prev2, prev, pp = [], 0.0, 0.0, 0.0
    P = 500.0
    while P <= 40000.0:
        z = rayleigh(rows, P)
        if prev > prev2 and prev >= z and prev > 14:
            peaks.append({"period_us": pp, "rayleigh_z": round(prev, 1)})
        prev2, prev, pp = prev, z, P
        P += 0.25
    peaks.sort(key=lambda x: -x["rayleigh_z"])
    bins = []
    nb = 35
    for i in range(nb):
        lo, hi = i * FRAME_P / nb, (i + 1) * FRAME_P / nb
        sel = [w for t, w in rows if lo <= t % FRAME_P < hi]
        bins.append({"phase_lo_us": round(lo), "attempts": len(sel), "wraps": sum(sel)})
    inw = lambda t: WINDOW[0] <= t % FRAME_P < WINDOW[1]   # noqa: E731
    w_seq = [w for _, w in rows]
    cond = {}
    for pw in (0, 1):
        for iw in (True, False):
            sel = [rows[i][1] for i in range(1, len(rows)) if w_seq[i - 1] == pw and inw(rows[i][0]) == iw]
            cond[f"prev_wrap={pw},in_window={iw}"] = {"n": len(sel), "wraps": sum(sel)}
    return {"method": "Rayleigh z of DONE-200 send times modulo P, P = 500..40000 us step 0.25 us",
            "peaks": peaks[:10], "frame_period_us": FRAME_P, "window_us": WINDOW, "phase_histogram": bins,
            "wraps_in_window": sum(w for t, w in rows if inw(t)), "wraps_total": sum(w_seq),
            "attempts_in_window": sum(1 for t, _ in rows if inw(t)), "attempts_total": len(rows),
            "conditional": cond,
            "lag1_pairs": sum(w_seq[i] and w_seq[i + 1] for i in range(len(w_seq) - 1)),
            "lag1_independent_expectation": round(sum(w_seq) ** 2 / len(w_seq), 1)}


def main():
    OUT.mkdir(exist_ok=True)
    caps = sorted(p for p in (HERE / "evidence").iterdir() if (p / "usb.raw").exists())
    summary = {"captures": {}}
    for c in caps:
        d = ev.analyse(c)
        pub = {k: v for k, v in d.items() if not k.startswith("_")}
        (OUT / f"evidence_{c.name}.json").write_text(json.dumps(pub, indent=1, default=str) + "\n")
        summary["captures"][c.name] = {k: pub[k] for k in ("records", "outcomes", "sequence_issues", "sessions",
                                                           "epochs", "trailing_bytes")}
        if c.name == "R2-bind-load-rx00-20261220-231839":
            ps = phase_scan(d)
            (OUT / "phase_scan.json").write_text(json.dumps(ps, indent=1) + "\n")
            summary["phase"] = {k: ps[k] for k in ("peaks", "wraps_in_window", "wraps_total", "attempts_in_window",
                                                    "attempts_total", "conditional", "lag1_pairs",
                                                    "lag1_independent_expectation")}
    hd = HERE / "harness"
    for script, name in (("sweep.py", "sweep.json"), ("flight_predict.py", "flight_predict.json"),
                         ("trace_paths.py", "trace_paths.json")):
        subprocess.run([sys.executable, script, str(OUT / name)], cwd=hd, check=True, stdout=subprocess.DEVNULL)
    summary["flight_predict"] = json.loads((OUT / "flight_predict.json").read_text())
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    tests = subprocess.run([sys.executable, "-m", "unittest", "tests/test_r2_research.py"], cwd=HERE,
                           capture_output=True, text=True)
    (OUT / "tests.log").write_text(tests.stdout + tests.stderr)
    inputs = sorted([*(HERE / "evidence").rglob("*"), *(P51 / "buildsrc/Multiprotocol").glob("*.ino"),
                     *(P51 / "buildsrc/Multiprotocol").glob("*.h"), P51 / "consolidated-build-r2/firmware.elf",
                     P51 / "consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin",
                     P51 / "host-harness/v13/SGF22_nrf24l01_V13_0030585a.ino", P51 / "host-harness/harness.cpp",
                     *HERE.glob("*.py"), *hd.glob("*.py"), hd / "a0_harness.cpp", *(HERE / "tests").glob("*.py")])
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    manifest = {"format": "p51-r2-research-manifest/1", "git_head_at_generation": commit,
                "python": platform.python_version(), "gxx": subprocess.run(["g++", "--version"], capture_output=True,
                                                                           text=True).stdout.splitlines()[0],
                "firmware": {"r2_artifact_commit": "897aca52b43be92631e012cddb5b874a3266ee85",
                             "r2_sha256": "e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4",
                             "v13_reference": "0030585a9302fcad39c986c70af89b88bbd3eb58"},
                "evidence_zip_sha256": "56b9f2880fbbb49b71014b0e0a2377034f3f998c9c4b6409d25da967de82ce3a",
                "unit_tests": tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip().splitlines()[-1],
                "inputs": {str(p.relative_to(P51)): sha(p) for p in inputs if p.is_file()},
                "outputs": {p.name: sha(p) for p in sorted(OUT.iterdir()) if p.is_file() and p.name != "MANIFEST.json"}}
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps({"outputs": sorted(manifest["outputs"]), "tests": manifest["unit_tests"]}, indent=1))


if __name__ == "__main__":
    main()
