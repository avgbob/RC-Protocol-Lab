#!/usr/bin/env python3
"""Build dist/P51-Hardware-Validation-Package.zip: everything for the single bench session, nothing else.

Deterministic: sorted entries, fixed timestamps and permissions, so two builds give the same SHA-256.
Every image is checked against its pinned hash before packaging.     python3 tools/build_validation_package.py"""
import hashlib, io, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "P51-Hardware-Validation-Package.zip"
TOP = "P51-Hardware-Validation-Package"
A = ROOT / "hopdiag-usb-audit"
IMAGES = {
    "images/P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin":
        (A / "fw/images/ctl-on-c2/P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2"),
    "images/P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin":
        (A / "fw/images/tfix/P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b"),
    "images/P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin":
        (A / "fw/images/timing/r2-ti/P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "20f286c9062d6b46bb418aa3704d5b833d6866f4074c8b5e5f1aad7a52fe80f9"),
    "images/P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin":
        (A / "fw/images/timing/tfix-ti/P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "7a81a75e2d597a916eba26e99acbf7fb8b2278d01cf67e9c56dc03d3ff26c7d0"),
    "images/P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin":
        (A / "fw/images/timing/ctl-ti/P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
         "3ab1641f99bcbfee22146f7d73ec077ef14c0c9793fdbeb208f9d63a93fa0fdd"),
    # experimental successor c3x r4 and its instrumented build: gated in the tool on a separate reviewer's ACCEPT
    "images/c3x/P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin":
        (A / "fw/images/experimental/ctl3x-r4/P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
         "8ee0df3568e75436421821a7593ab8c24836327817848ff6b70f71ceaa6a4aed"),
    "images/c3x/P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin":
        (A / "fw/images/experimental/ctl3x-r4-ti/P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
         "cea5b8923a45df0f9188fec3f9acfbf96f9d9d31972bc903186f4ed9876f323d"),
    "images/R2-reference/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin":
        (ROOT / "p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin",
         "e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4"),
}
FILES = {
    "HARDWARE_VALIDATION_PLAN.md": A / "HARDWARE_VALIDATION_PLAN.md",
    "Run-Validation.ps1": A / "host/Run-Validation.ps1",
    "Run-Validation.cmd": A / "host/Run-Validation.cmd",
    "host/p51_validation.py": A / "host/p51_validation.py",
    "host/p51ctl_host.py": A / "host/p51ctl_host.py",
    "host/p51ctl_link.py": ROOT / "hopdiag-ng/host/p51ctl_link.py",
    "host/p51ctl_model.py": A / "tools/p51ctl_model.py",
    "images/USBCTL2_BENCH_PROVENANCE.json": A / "fw/images/ctl-on-c2/BENCH_PROVENANCE.json",
    "images/TFIX1_BENCH_PROVENANCE.json": A / "fw/images/tfix/BENCH_PROVENANCE.json",
    "images/R2_TI1_BENCH_PROVENANCE.json": A / "fw/images/timing/r2-ti/BENCH_PROVENANCE.json",
    "images/TFIX1_TI1_BENCH_PROVENANCE.json": A / "fw/images/timing/tfix-ti/BENCH_PROVENANCE.json",
    "images/USBCTL2_TI1_BENCH_PROVENANCE.json": A / "fw/images/timing/ctl-ti/BENCH_PROVENANCE.json",
    "reference/TIMING_INSTRUMENTATION.md": ROOT / "takeover/timing/TIMING_INSTRUMENTATION.md",
    "reference/CONTROL_PROTOCOL.md": A / "CONTROL_PROTOCOL.md",
    "reference/FIRST_HARDWARE_TEST.md": A / "FIRST_HARDWARE_TEST.md",
    "reference/R2-baseline/usb.raw": ROOT / "p51-v13/r2-research/evidence/R2-bind-load-rx00-20261220-231839/usb.raw",
    "reference/R2-baseline/summary.json": ROOT / "p51-v13/r2-research/evidence/R2-bind-load-rx00-20261220-231839/summary.json",
}
VENDOR = ROOT / "p51-v13/contributor-kit/vendor"
README = """P51 hardware validation package (BENCH-ONLY, aircraft OFF)

NOT YET CLEARED FOR HARDWARE: nothing here may be flashed until the operator authorizes hardware operation, and the
USBCTL2 steps (T3, A) also wait for a separate reviewer. See HARDWARE_VALIDATION_PLAN.md.

1. Read HARDWARE_VALIDATION_PLAN.md (one session, about 35 minutes, five flashes; T steps are measurement only).
2. Rehearse on the PC, no hardware:   Run-Validation.cmd -SelfTest
3. T1 Flash images\\P51_R2_TI1_...,          then: Run-Validation.cmd -Stage TI-R2 -Port COM4
4. T2 Flash images\\P51_R2_TFIX1_TI1_...,    then: Run-Validation.cmd -Stage TI-TFIX1 -Port COM4
5. B  Flash images\\P51_R2_TFIX1_BENCH...,   then: Run-Validation.cmd -Stage TFIX1 -Port COM4
6. T3 Flash images\\P51_R2_USBCTL2_TI1_...,  then: Run-Validation.cmd -Stage TI-USBCTL2 -Port COM4
7. A  Flash images\\P51_R2_USBCTL2_BENCH..., then: Run-Validation.cmd -Stage USBCTL1 -Port COM4 (stage name; USBCTL2 image)
8. Flash your normal firmware back. Return validation\\P51-validation-evidence.zip.

Radio: MULTI, SGF22, F35, AETR, RX 00, Option 2 for the whole session. Python 3.8+; pyserial is bundled.
The images are BENCH-ONLY and HARDWARE-UNVALIDATED. The TI images are instrumented measurement builds, never
candidates. Nothing here authorises aircraft-on control.
Source: avgbob/RC-Protocol-Lab, branch claude/unified-protocol-lab-takeover.
"""


def sha(b): return hashlib.sha256(b).hexdigest()


def build():
    entries = {"README.txt": README.replace("\n", "\r\n").encode()}
    for name, (src, want) in IMAGES.items():
        b = src.read_bytes()
        if sha(b) != want:
            sys.exit(f"{src}: SHA-256 {sha(b)} != pinned {want}")
        entries[name] = b
    for name, src in FILES.items():
        entries[name] = src.read_bytes()
    for p in sorted(VENDOR.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            entries["host/vendor/" + p.relative_to(VENDOR).as_posix()] = p.read_bytes()
    entries["SHA256SUMS.txt"] = "".join(f"{sha(entries[n])}  {n}\n" for n in sorted(entries)).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(entries):
            info = zipfile.ZipInfo(f"{TOP}/{n}", date_time=(2026, 12, 21, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED; info.external_attr = 0o644 << 16
            z.writestr(info, entries[n])
    OUT.parent.mkdir(exist_ok=True); OUT.write_bytes(buf.getvalue())
    print(f"{OUT.relative_to(ROOT)} {len(buf.getvalue())} bytes SHA-256 {sha(buf.getvalue())} ({len(entries)} files)")


if __name__ == "__main__":
    build()
