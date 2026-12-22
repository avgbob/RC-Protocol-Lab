#!/usr/bin/env python3
"""Write review-packages/<name>/MANIFEST.json: exact hashes of every source tree file and binary a reviewer needs,
computed from the working tree (never typed by hand), plus the commit. verify.py in each package re-checks them.
    python3 tools/build_review_packages.py [--check]"""
import hashlib, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
A = "hopdiag-usb-audit/"
PACKAGES = {
    "usbctl-comparative": {
        "binaries": [A + "fw/images/ctl-on-c2/P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/experimental/ctl3x-r4/P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/experimental/ctl3x-r5/P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/experimental/ctl3x/P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/ctl-on/P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
                     "p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin"],
        "elfs": [A + "fw/images/ctl-on-c2/firmware.elf.xz", A + "fw/images/experimental/ctl3x-r4/firmware.elf.xz",
                 A + "fw/images/experimental/ctl3x-r5/firmware.elf.xz",
                 A + "fw/images/experimental/ctl3x/firmware.elf.xz", A + "fw/images/ctl-on/firmware.elf.xz"],
        "source_trees": [A + "fw/control-src/Multiprotocol", A + "fw/control3x-src/Multiprotocol"],
        "fixtures": [A + "tests/fw_vectors.json", "takeover/verification/results/repro_c1_510b8ec1.json",
                     "takeover/verification/results/repro_c2_5a45c491.json", "takeover/verification/results/c3x_r4_cost.json"],
        "documents": [A + "CONTROL_PROTOCOL.md", "takeover/verification/DTR_RECONNECT_GUARANTEES.md",
                      "takeover/verification/RECONNECT_LATCH_C3X.md", "takeover/REVIEWER_HANDOFF_USBCTL2.md"],
    },
    "usbctl3-c4r3": {   # corrective revision for RA-01 and RA-02; takeover/verification/USBCTL3_C4R3_REPORT.md
        "binaries": [A + "fw/images/ctl-on-c4r3/P51_R2_USBCTL3_C4R3_CANDIDATE_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/ctl-on-c4/P51_R2_USBCTL3_C4_CANDIDATE_HW_UNVALIDATED_AETR.bin"],
        "elfs": [A + "fw/images/ctl-on-c4r3/firmware.elf.xz", A + "fw/images/ctl-on-c4/firmware.elf.xz"],
        "source_trees": [A + "fw/control4r3-src/Multiprotocol", A + "fw/control4-src/Multiprotocol",
                         "takeover/verification/results/usbctl3-c4r3"],
        "fixtures": [A + "fw/build_variants.py", A + "harness/p51ctl_harness.cpp", A + "tests/fwctl.py",
                     A + "tests/test_p51ctl_firmware.py", "takeover/verification/usbctl3_emu.py", "takeover/verification/usbdrv_emu.py",
                     "takeover/verification/test_usbctl3_r3.py", "takeover/verification/test_usbctl3_matrix.py",
                     "takeover/verification/usbctl3_expected_failures.json", "takeover/verification/test_restart_invariant.py",
                     "takeover/verification/test_reconnect_latch_c3x.py", "hopdiag-ng/host/p51ctl_link.py",
                     "hopdiag-ng/host/tests/test_p51ctl_link.py"],
        "documents": [A + "CONTROL_PROTOCOL.md", "takeover/verification/USBCTL3_C4R3_REPORT.md"],
    },
    "usbctl3": {   # USBCTL3 (c4 r2) for the independent Claude reviewer; takeover/REVIEWER_HANDOFF_USBCTL3.md
        "binaries": [A + "fw/images/ctl-on-c4/P51_R2_USBCTL3_C4_CANDIDATE_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/experimental/ctl4-r1/P51_R2_USBCTL3_C4_CANDIDATE_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/ctl-on-c2/P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/experimental/ctl3x-r5/P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
                     A + "fw/images/tfix/P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"],
        "elfs": [A + "fw/images/ctl-on-c4/firmware.elf.xz", A + "fw/images/experimental/ctl4-r1/firmware.elf.xz",
                 A + "fw/images/ctl-on-c2/firmware.elf.xz", A + "fw/images/experimental/ctl3x-r5/firmware.elf.xz"],
        "source_trees": [A + "fw/control4-src/Multiprotocol", A + "fw/control3x-src/Multiprotocol", A + "fw/control-src/Multiprotocol",
                         "takeover/verification/results/usbctl3"],
        "fixtures": [A + "fw/build_variants.py", A + "harness/p51ctl_harness.cpp", A + "tests/fwctl.py",
                     A + "tests/test_p51ctl_firmware.py", "takeover/verification/usbctl3_emu.py",
                     "takeover/verification/test_usbctl3_matrix.py", "takeover/verification/usbctl3_expected_failures.json",
                     "takeover/verification/test_restart_invariant.py", "takeover/verification/test_reconnect_latch_c3x.py",
                     "takeover/verification/repro_usbctl1.py"],
        "documents": [A + "CONTROL_PROTOCOL.md", "takeover/REVIEWER_HANDOFF_USBCTL3.md", "takeover/verification/USBCTL3_REPORT.md",
                      "takeover/verification/REVIEW_R02_R05_REPRODUCTION.md", "takeover/verification/R01_FINDING_AND_PLAN.md"],
    },
    "timing-instrumentation": {
        "binaries": [A + f"fw/images/{d}" for d in (
            "timing/r2-ti/P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
            "timing/tfix-ti/P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
            "timing/ctl-ti/P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
            "experimental/ctl3x-r4-ti/P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
            "experimental/ctl3x-r5-ti/P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
            "tfix/P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin")],
        "elfs": [],
        "source_trees": ["takeover/timing"],
        "fixtures": ["takeover/timing/results_compiled_diff.json", "takeover/timing/results_emulated.json",
                     "takeover/timing/results_overhead.json",
                     "p51-v13/r2-research/evidence/R2-bind-load-rx00-20261220-231839/usb.raw"],
        "documents": ["takeover/timing/TIMING_INSTRUMENTATION.md", A + "HARDWARE_VALIDATION_PLAN.md"],
    },
    "hosted-security": {
        "binaries": [], "elfs": [],
        "source_trees": ["hopdiag-ng/hosted", "contracts"],
        "fixtures": ["hopdiag-ng/host/tests/data/hopdiag_one_trial.lines"],
        "documents": ["takeover/PR5_HOSTED_INTEGRATION_REVIEW.md", "contracts/SHARED_INTERFACE_CONTRACTS.md"],
    },
}


# Packages of a finished review: their manifest stays as reviewed. Shared files (contract, emulator, tests) moved on
# afterwards, so --check compares the manifest with the named commit, and its images, ELFs and firmware source with the tree.
FROZEN = {"usbctl3": "9d9b248",         # c4 r2, reviewed and rejected
          "usbctl3-c4r3": "e27ba21"}     # as submitted for review; shared tests and host files move on in this branch


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def tree(rel):
    files = sorted(f for f in (ROOT / rel).rglob("*") if f.is_file() and "__pycache__" not in f.parts)
    h = hashlib.sha256()
    for f in files:
        h.update(f.relative_to(ROOT).as_posix().encode() + b"\0" + sha(f).encode() + b"\n")
    return {"files": len(files), "tree_sha256": h.hexdigest()}


def manifest(name):
    spec = PACKAGES[name]
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    m = {"package": name, "format": "rc-lab-review-package/1", "built_from_commit": commit,
         "note": "Hashes computed from the working tree by tools/build_review_packages.py; verify.py re-checks them."}
    for k in ("binaries", "elfs", "fixtures", "documents"):
        m[k] = {r: {"sha256": sha(ROOT / r), "bytes": (ROOT / r).stat().st_size} for r in spec[k]}
    m["source_trees"] = {r: tree(r) for r in spec["source_trees"]}
    return m


def main():
    check = "--check" in sys.argv
    for name in PACKAGES:
        d = ROOT / "review-packages" / name; d.mkdir(parents=True, exist_ok=True)
        f = d / "MANIFEST.json"
        if name in FROZEN:
            old = json.loads(f.read_text())
            if (ROOT / ".git").exists():
                ref = subprocess.run(["git", "show", f"{FROZEN[name]}:{f.relative_to(ROOT)}"], cwd=ROOT, capture_output=True)
                if ref.returncode == 0 and ref.stdout != f.read_bytes(): sys.exit(f"{name}: frozen manifest was edited")
            for k in ("binaries", "elfs"):
                for r, v in old[k].items():
                    if sha(ROOT / r) != v["sha256"]: sys.exit(f"{name}: {r} differs from the reviewed file")
            for r, v in old["source_trees"].items():
                if "/fw/" in r and tree(r) != v: sys.exit(f"{name}: {r} differs from the reviewed source")
            print(f"{name}: frozen at {FROZEN[name]}; images, ELFs and firmware source unchanged"); continue
        m = manifest(name)
        if check:
            old = json.loads(f.read_text())
            for k in ("binaries", "elfs", "fixtures", "documents", "source_trees"):
                if old[k] != m[k]:
                    sys.exit(f"{name}: {k} changed since the manifest was written; rebuild it")
            print(f"{name}: manifest matches the tree")
        else:
            f.write_text(json.dumps(m, indent=1) + "\n"); print(f"{name}: {f.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
