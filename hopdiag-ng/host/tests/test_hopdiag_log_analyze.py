#!/usr/bin/env python3
"""Offline integration: the unified GUI's log-analysis request, the existing analyzer, and the report.

No serial port is opened. This is not a hardware test and it does not start Docker.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
APP = os.path.join(REPO, "hopdiag-ng", "app", "hdng_app.py")
UI = os.path.join(REPO, "hopdiag-ng", "app", "ui.html")
DATA = os.path.join(HERE, "data")
CONFIRM = "I authorize analysis of this capture"
PORT = 8797
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def sha_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def normalize(report):
    lines = report.splitlines()
    if lines:
        lines[0] = re.sub(r"log \S+", "log CAPTURE", lines[0])
    return "\n".join(lines)


def direct(script, text):
    folder = tempfile.mkdtemp(prefix="hdng-direct-")
    path = os.path.join(folder, "capture.lines")
    out = os.path.join(folder, "out")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text if text.endswith("\n") else text + "\n")
    result = subprocess.run(
        [sys.executable, script, path, "--out", out, "--no-windows"],
        capture_output=True, text=True, check=False,
    )
    report = open(os.path.join(out, "report.txt"), encoding="utf-8").read()
    shutil.rmtree(folder)
    return result.returncode, report


def post(port, token, payload):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/hopdiag-log/analyze" % port,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-HDNG-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return res.status, json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def start(port, root, extra_env=None):
    env = os.environ.copy()
    env.pop("MPMV2_DIR", None)
    if extra_env:
        env.update(extra_env)
    proc = subprocess.Popen(
        [sys.executable, APP, "--root", root, "--http-port", str(port), "--no-browser"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
    )
    token = None
    for _ in range(40):
        if proc.poll() is not None:
            print(proc.stdout.read().decode("utf-8", "replace")[-2000:])
            break
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=1) as res:
                page = res.read().decode("utf-8")
            token = re.search(r'const TOKEN="([0-9a-f]+)"', page).group(1)
            return proc, token, page
        except Exception:
            time.sleep(0.25)
    proc.kill()
    raise SystemExit("the unified GUI did not start")


def stop(proc):
    proc.terminate()
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        proc.kill()


def main():
    page_src = open(UI, encoding="utf-8").read()
    check("I authorize analysis of this capture" in page_src, "the unified page contains the authorization phrase")
    check('api("hopdiag-log/analyze","POST"' in page_src, "the unified page submits to the analyzer route")
    check("There is no default build" in page_src, "the page states that 3.1 is not a default")

    root = tempfile.mkdtemp(prefix="hdng-analyze-")
    proc, token, page = start(PORT, root)
    try:
        check(CONFIRM in page, "the served page includes the authorization phrase")
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/api/hopdiag-log/compatibility" % PORT, timeout=10)
            check(False, "compatibility without the page token is refused")
        except urllib.error.HTTPError as exc:
            check(exc.code == 403, "compatibility without the page token is refused")
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/hopdiag-log/compatibility" % PORT,
            headers={"X-HDNG-Token": token},
        )
        with urllib.request.urlopen(req, timeout=10) as res:
            compat = json.loads(res.read().decode("utf-8"))
        check(compat["default_build"] is None, "compatibility document has no default build")
        check(any(row["build"] == "3.1" and row["hd"].startswith("hopdiag/3.1/") for row in compat["builds"]),
              "3.1 is listed as its own analyzer")
        builds = {row["build"]: row["hd_sha256"] for row in compat["builds"]}
        check(builds["3.1"] != builds["3.0"] and builds["3.2"] == builds["3.4.1"],
              "documented hashes distinguish 3.0, 3.1, and the shared 3.2–3.4.1 copy")

        trial = open(os.path.join(DATA, "hopdiag_one_trial.lines"), encoding="utf-8").read()
        trial_sha = hashlib.sha256(trial.encode("utf-8")).hexdigest()
        status, denied = post(PORT, token, {"lines": trial, "confirm": "please analyze"})
        check(status == 400 and "explicit authorization" in denied["error"], "missing authorization is refused")

        status, result = post(PORT, token, {"lines": trial, "confirm": CONFIRM})
        check(status == 200 and result["build"] == "3.1", "the 3.1 fixture selects the 3.1 analyzer")
        check(result["tool"] == "hopdiag/3.1/tools/hopdiag_host/f35hd_analyze.py", "the 3.1 fixture does not use a later copy")
        check(result["capture_sha256"] == trial_sha == sha_file(os.path.join(DATA, "hopdiag_one_trial.lines")),
              "the returned hash is the submitted capture")
        check(result["retain_one"] is None, "a mode A log does not invoke the retain-one analyzer")
        code, report = direct(os.path.join(REPO, result["tool"]), trial)
        check(code == result["exitCode"] == 0, "analyzer exit status matches a direct run")
        check(normalize(report) == normalize(result["report"]), "the GUI report matches direct execution")
        check((result["crossCheck"] or "").startswith("ANALYZER CROSS-CHECK: PASS"), "the cross-check line is in the result")

        later = open(os.path.join(DATA, "hopdiag_build_3_4.lines"), encoding="utf-8").read()
        status, result34 = post(PORT, token, {"lines": later, "confirm": CONFIRM})
        check(status == 200 and result34["tool"].startswith("hopdiag/3.4/"), "a 3.4 token selects the 3.4 copy, not 3.1")
        code, report = direct(os.path.join(REPO, result34["tool"]), later)
        check(normalize(report) == normalize(result34["report"]) and code == result34["exitCode"],
              "the 3.4 report matches direct execution of that copy")

        unknown = open(os.path.join(DATA, "hopdiag_build_unknown.lines"), encoding="utf-8").read()
        status, bad = post(PORT, token, {"lines": unknown, "confirm": CONFIRM})
        check(status == 400 and "does not fall back to 3.1" in bad["error"], "an unknown build is not sent to 3.1")

        status, again = post(PORT, token, {"lines": trial, "confirm": CONFIRM})
        check(status == 200 and again["crossCheck"] == result["crossCheck"], "a refused log does not break the next analysis")
    finally:
        stop(proc)

    empty = tempfile.mkdtemp(prefix="hdng-no-analyzer-")
    root2 = tempfile.mkdtemp(prefix="hdng-analyze-down-")
    proc, token, _page = start(PORT + 1, root2, {"HDNG_HOPDIAG_ROOT": empty})
    try:
        status, down = post(PORT + 1, token, {"lines": trial, "confirm": CONFIRM})
        check(status == 503 and trial_sha in down["error"] and "not available" in down["error"],
              "a missing analyzer names the capture hash and stays an error")
        status, down2 = post(PORT + 1, token, {"lines": trial, "confirm": CONFIRM})
        check(status == 503 and "not available" in down2["error"], "the failed service still answers a second request")
    finally:
        stop(proc)
    print("HOPDIAG LOG ANALYSIS " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
