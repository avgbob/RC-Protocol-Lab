#!/usr/bin/env python3
"""Differential checks against preserved logs and labeled fixtures.

Preserved simulator logs are hopdiag 3.1, despite the directory name. The historical
bench log is hopdiag 3.4.1-usb and contains mode S and retain-one records. Builds
3.0, 3.2, 3.3 and plain 3.4 have no preserved capture in this tree; the small logs
this file builds for them are fixtures and are named as fixtures.

No serial port is opened. Docker is not started. This is not a hardware test.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

import test_hopdiag_log_analyze as lab

PORT = 8807
SIM = [
    "hopdiag/sim_logs_3.1_to_3.4.1/M_cont.log",
    "hopdiag/sim_logs_3.1_to_3.4.1/M_iso.log",
    "hopdiag/sim_logs_3.1_to_3.4.1/X_10_0.log",
    "hopdiag/sim_logs_3.1_to_3.4.1/X_11_0.log",
]
SIM_ANALYZED = "hopdiag/sim_logs_3.1_to_3.4.1/X_10_0.log"
BENCH = "research/F35_V11_V13_CONFIRMATION_RUN_20261217/raw/hdagent_lab/raw_20261217_230707.log"
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def git_show(rel):
    return subprocess.check_output(["git", "show", "HEAD:" + rel], cwd=lab.REPO)


def git_grep(pattern):
    result = subprocess.run(
        ["git", "grep", "-I", "-l", "-F", "-e", pattern, "HEAD", "--", "*.log", "*.lines", "*.raw"],
        cwd=lab.REPO, capture_output=True, text=True, check=False,
    )
    if result.returncode not in (0, 1):
        raise SystemExit(result.stderr)
    return sorted(line.split(":", 1)[1] for line in result.stdout.splitlines() if line.startswith("HEAD:"))


def xor_line(body):
    total = 0
    for ch in body:
        total ^= ord(ch)
    return "%s*%02X" % (body, total)


def post(port, token, filename, content):
    payload = {
        "filename": filename,
        "content_b64": base64.b64encode(content).decode("ascii"),
        "confirm": lab.CONFIRM,
    }
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/hopdiag-log/analyze" % port,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-HDNG-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as res:
            return res.status, json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def direct_sr(script, text, full_ident):
    folder = tempfile.mkdtemp(prefix="hdng-sr-direct-")
    path = os.path.join(folder, "capture.lines")
    csv_path = os.path.join(folder, "retain.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text if text.endswith("\n") else text + "\n")
    cmd = [sys.executable, script, path, "--csv", csv_path]
    if full_ident:
        cmd.append("--full-ident")
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return result.returncode, result.stdout


def h_versions(content):
    found = set()
    for raw in content.decode("utf-8").splitlines():
        line = raw.strip()
        if " " in line and line[:4].isdigit():
            line = line.split(" ", 1)[1].strip()
        if line.startswith("H,"):
            found.add(line.split("*", 1)[0].split(",")[3])
    return found


def mode_counts(content):
    modes = {}
    d_records = 0
    for raw in content.decode("utf-8").splitlines():
        line = raw.strip()
        if " " in line and line[:4].isdigit():
            line = line.split(" ", 1)[1].strip()
        if line.startswith("D,"):
            d_records += 1
        elif line.startswith("C,"):
            mode = line.split("*", 1)[0].split(",")[3]
            modes[mode] = modes.get(mode, 0) + 1
    return modes, d_records


def selector_fixture(build):
    """One-trial fixture with only the H build token changed. Not a preserved log."""
    out = []
    for line in open(os.path.join(lab.DATA, "hopdiag_one_trial.lines"), encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("H,"):
            line = xor_line("H,4,5000,hopdiag,%s,8,146,0,0,0" % build)
        out.append(line)
    return ("\n".join(out) + "\n").encode("utf-8")


def mode_s_fixture(build):
    """Fixture: mode field 9 plus a D record, so f35sr_analyze.py runs. Not historical."""
    out = []
    for line in open(os.path.join(lab.DATA, "hopdiag_one_trial.lines"), encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("C,"):
            fields = line.split("*", 1)[0].split(",")
            fields[3] = "9"
            fields[8] = "1"
            line = xor_line(",".join(fields))
        elif line.startswith("H,"):
            line = xor_line("H,4,5000,hopdiag,%s,8,146,0,0,0" % build)
        out.append(line)
    out.append(xor_line("D,5,1,0"))
    return ("\n".join(out) + "\n").encode("utf-8")


def compare(port, token, root, filename, content, evidence, build, sr):
    status, result = post(port, token, filename, content)
    check(result.get("build") == build and result.get("tool", "").startswith("hopdiag/%s/" % build),
          "%s %s selects %s" % (evidence, filename, build))
    check(result.get("capture_sha256") == hashlib.sha256(content).hexdigest(),
          "%s %s hash is the original bytes" % (evidence, filename))
    preserved = result.get("preserved")
    check(bool(preserved) and open(os.path.join(root, preserved), "rb").read() == content,
          "%s %s preserved bytes match the original file" % (evidence, filename))
    code, report = lab.direct(os.path.join(lab.REPO, result["tool"]), content.decode("utf-8"))
    check(code == result["exitCode"] and lab.normalize(report) == lab.normalize(result["report"]),
          "%s %s f35hd report matches direct execution" % (evidence, filename))
    if sr:
        check(result.get("retain_one") is not None and result["retain_one"]["tool"].startswith("hopdiag/%s/" % build),
              "%s %s runs the %s retain-one analyzer" % (evidence, filename, build))
        full = build == "3.4.1"
        sr_code, sr_out = direct_sr(os.path.join(lab.REPO, result["retain_one"]["tool"]), content.decode("utf-8"), full)
        check(sr_code == result["retain_one"]["exitCode"] and sr_out == result["retain_one"]["report"],
              "%s %s retain-one output matches direct execution" % (evidence, filename))
        ok = code == 0 and sr_code == 0
    else:
        check(result.get("retain_one") is None, "%s %s does not run a retain-one analyzer" % (evidence, filename))
        ok = code == 0
    check(result.get("ok") is ok and status == (200 if ok else 422),
          "%s %s success flag follows the analyzer exit codes" % (evidence, filename))
    check(result.get("deployment") == "localhost-python" and result.get("hardware_validated") is False
          and result.get("sends_commands") is False,
          "%s %s is marked localhost Python, not hardware-validated" % (evidence, filename))
    return result


def main():
    for rel in SIM:
        content = git_show(rel)
        check(h_versions(content) == {"hopdiag 3.1"},
              "preserved-simulator %s H records are hopdiag 3.1, not a later build" % os.path.basename(rel))
    check(sorted(git_grep("hopdiag 3.1")) == SIM,
          "the only preserved captures containing hopdiag 3.1 are the simulator logs")
    check(git_grep("hopdiag,3.1") == ["hopdiag-ng/host/tests/data/hopdiag_one_trial.lines"],
          "the build-field 3.1 file is a fixture, not preserved evidence")
    check(git_grep("hopdiag 3.0") == [] and git_grep("hopdiag,3.0") == [],
          "no preserved capture and no fixture file names hopdiag 3.0")
    check(git_grep("hopdiag 3.2") == [] and git_grep("hopdiag,3.2") == [],
          "no preserved capture and no fixture file names hopdiag 3.2")
    check(git_grep("hopdiag 3.3") == [] and git_grep("hopdiag,3.3") == [],
          "no preserved capture and no fixture file names hopdiag 3.3")
    check(git_grep("hopdiag 3.4,") == [] and git_grep("hopdiag 3.4-usb") == []
          and git_grep("hopdiag,3.4,") == ["hopdiag-ng/host/tests/data/hopdiag_build_3_4.lines"],
          "plain 3.4 has no preserved capture; the only 3.4 file is a selector fixture")
    bench_hits = [p for p in git_grep("hopdiag 3.4.1") if p.endswith(".log")]
    check(bench_hits == [BENCH],
          "the only preserved hopdiag 3.4.1 capture is the historical bench log")

    bench = git_show(BENCH)
    modes, d_records = mode_counts(bench)
    check(h_versions(bench) == {"hopdiag 3.4.1-usb"}, "historical-bench H records are hopdiag 3.4.1-usb")
    check(modes.get("9", 0) > 0 and d_records > 0 and modes.get("0", 0) > 0,
          "historical-bench log contains mode S (mode 9) and retain-one D records")

    root = tempfile.mkdtemp(prefix="hdng-diff-")
    proc, token, _page = lab.start(PORT, root)
    try:
        sim = git_show(SIM_ANALYZED)
        sim_modes, sim_d = mode_counts(sim)
        check(sim_modes.get("9", 0) == 0 and sim_d == 0,
              "preserved-simulator X_10_0.log is not a mode S or retain-one log")
        sim_result = compare(PORT, token, root, "X_10_0.log", sim, "preserved-simulator", "3.1", sr=False)
        check(sim_result["ok"] is True and sim_result["exitCode"] == 0
              and (sim_result.get("crossCheck") or "").startswith("ANALYZER CROSS-CHECK: PASS"),
              "preserved-simulator X_10_0.log passes and is shown as a successful analysis")

        bench_result = compare(PORT, token, root, "raw_20261217_230707.log", bench, "historical-bench", "3.4.1", sr=True)
        check(bench_result["ok"] is False and bench_result["exitCode"] != 0
              and "FAIL" in (bench_result.get("crossCheck") or ""),
              "historical-bench f35hd failure is not a successful analysis")
        check(bench_result["retain_one"]["exitCode"] == 0,
              "historical-bench retain-one exit 0 does not turn the failed f35hd run into a success")

        for build in ("3.0", "3.2"):
            compare(PORT, token, root, "fixture-%s.lines" % build, selector_fixture(build),
                    "fixture", build, sr=False)
        for build in ("3.3", "3.4"):
            mode = compare(PORT, token, root, "fixture-mode-s-%s.lines" % build, mode_s_fixture(build),
                           "fixture-mode-s", build, sr=True)
            check(mode["ok"] is False and mode["exitCode"] != 0 and mode["retain_one"]["exitCode"] == 0,
                  "fixture-mode-s %s keeps a failed f35hd report from being a successful analysis" % build)
    finally:
        lab.stop(proc)
    print("HOPDIAG DIFFERENTIAL " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
