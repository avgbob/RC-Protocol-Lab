#!/usr/bin/env python3
"""Offline integration: the unified GUI's log-analysis request, the existing analyzer, and the report.

No serial port is opened. This is not a hardware test and it does not start Docker.
"""

import base64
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


def checksummed(body):
    total = 0
    for ch in body:
        total ^= ord(ch)
    return ("%s*%02X\n" % (body, total)).encode("ascii")


def replace_h(payload, h_body):
    out = []
    for line in payload.splitlines(keepends=True):
        out.append(checksummed(h_body) if line.startswith(b"H,") else line)
    return b"".join(out)


def post(port, token, filename, content, confirm):
    return post_json(port, token, {
        "filename": filename,
        "content_b64": base64.b64encode(content).decode("ascii"),
        "confirm": confirm,
    })


def post_json(port, token, payload):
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
    check('fetch("/api/hopdiag-log/analyze"' in page_src, "the unified page submits the original file bytes")
    check("content_b64" in page_src, "the page sends base64 of the file bytes rather than re-encoded text")
    check("Not a successful analysis" in page_src, "a failed analyzer run is not labelled as success")
    check("There is no default build" in page_src, "the page states that 3.1 is not a default")
    check("Localhost Python, not a hosted site." in page_src, "the page says this is localhost Python, not a hosted site")
    check('data-result="success"' in page_src and 'data-result="failed"' in page_src,
          "success and failure are separate visible results")
    sys.path.insert(0, os.path.join(REPO, "hopdiag-ng", "app"))
    import hopdiag_log_analyze as HA
    try:
        HA.analyze_capture("not bytes", CONFIRM, "a.lines")
        check(False, "decoded text is refused by the analyzer module")
    except HA.AnalyzeError as exc:
        check("original file bytes" in str(exc), "decoded text is refused by the analyzer module")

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

        trial_path = os.path.join(DATA, "hopdiag_one_trial.lines")
        trial = open(trial_path, "rb").read()
        trial_sha = hashlib.sha256(trial).hexdigest()
        status, denied = post(PORT, token, "hopdiag_one_trial.lines", trial, "please analyze")
        check(status == 400 and "explicit authorization" in denied["error"], "missing authorization is refused")

        status, result = post(PORT, token, "hopdiag_one_trial.lines", trial, CONFIRM)
        check(status == 200 and result.get("ok") is True and result["build"] == "3.1", "the 3.1 fixture selects the 3.1 analyzer")
        check(result["tool"] == "hopdiag/3.1/tools/hopdiag_host/f35hd_analyze.py", "the 3.1 fixture does not use a later copy")
        check(result["kind"] == "lines", "a .lines file stays a text log")
        check(result["capture_sha256"] == trial_sha == sha_file(trial_path), "the returned hash is the original file bytes")
        preserved = os.path.join(root, result["preserved"])
        check(open(preserved, "rb").read() == trial, "the preserved file is the original bytes")
        check(result["retain_one"] is None, "a mode A log does not invoke the retain-one analyzer")
        code, report = direct(os.path.join(REPO, result["tool"]), trial.decode("utf-8"))
        check(code == result["exitCode"] == 0, "analyzer exit status matches a direct run")
        check(normalize(report) == normalize(result["report"]), "the GUI report matches direct execution")
        check((result["crossCheck"] or "").startswith("ANALYZER CROSS-CHECK: PASS"), "the cross-check line is in the result")

        status, raw_ok = post(PORT, token, "hopdiag_one_trial.raw", trial, CONFIRM)
        check(status == 200 and raw_ok["kind"] == "text-raw" and raw_ok["capture_sha256"] == trial_sha,
              "a text logger .raw is accepted and hashed as the original bytes")
        status, as_log = post(PORT, token, "hopdiag_one_trial.log", trial, CONFIRM)
        check(status == 200 and as_log["kind"] == "text-log" and as_log["capture_sha256"] == trial_sha,
              "a .log file stays text and keeps the same original hash")
        stripped = trial[:-1]
        status, no_nl = post(PORT, token, "no-newline.lines", stripped, CONFIRM)
        check(status == 200 and no_nl["working_copy_newline_added"] is True, "a missing final newline is only added to the working copy")
        check(no_nl["capture_sha256"] == hashlib.sha256(stripped).hexdigest(), "the reported hash omits the added newline")
        check(open(os.path.join(root, no_nl["preserved"]), "rb").read() == stripped, "the preserved file omits the added newline")
        crlf = trial.replace(b"\n", b"\r\n")
        status, crlf_result = post(PORT, token, "crlf.lines", crlf, CONFIRM)
        check(status == 200 and crlf_result["capture_sha256"] == hashlib.sha256(crlf).hexdigest() != trial_sha,
              "CRLF bytes are hashed as submitted, not rewritten to LF")
        check(open(os.path.join(root, crlf_result["preserved"]), "rb").read() == crlf, "the preserved CRLF file is not re-encoded")
        binary = b"\x00\x01\xffraw-evidence"
        binary_sha = hashlib.sha256(binary).hexdigest()
        status, rejected = post(PORT, token, "capture.raw", binary, CONFIRM)
        check(status == 400 and "binary" in rejected["error"] and binary_sha in rejected["error"],
              "binary .raw is refused and its original hash is reported")
        check(open(os.path.join(root, "hopdiag-log-originals", binary_sha), "rb").read() == binary,
              "refused binary evidence is preserved unchanged")
        prose = b"this is not a firmware log\n"
        status, prose_raw = post(PORT, token, "notes.raw", prose, CONFIRM)
        check(status == 400 and "not the text logger format" in prose_raw["error"],
              "UTF-8 .raw that is not logger text is not converted")
        status, csv_name = post(PORT, token, "capture.csv", trial, CONFIRM)
        check(status == 400 and "unsupported file type" in csv_name["error"], "an unsupported suffix is not analyzed")

        bad = trial.replace(b"*3E\n", b"*00\n", 1)
        status, corrupt = post(PORT, token, "broken.lines", bad, CONFIRM)
        check(status == 400 and "XOR checksum" in corrupt["error"], "a corrupt H record is not trusted")
        extra = trial.replace(b"*3E\n", b"*3EAA\n", 1)
        status, tail = post(PORT, token, "tail.lines", extra, CONFIRM)
        check(status == 400 and "checksum does not end the record" in tail["error"],
              "bytes after *HH are not a valid H checksum")
        spaced = trial.replace(b"*3E\n", b"*3E \n", 1)
        status, space = post(PORT, token, "space.lines", spaced, CONFIRM)
        check(status == 400 and "checksum does not end the record" in space["error"],
              "a trailing space after *HH is not an allowed suffix")
        trailing = trial.replace(b"*3E\n", b"*3E junk\n", 1)          # issue #4: valid checksum, then extra bytes
        status, suffix = post(PORT, token, "suffix.lines", trailing, CONFIRM)
        check(status == 400 and "XOR checksum" in suffix["error"], "an H record with bytes after its checksum is not trusted")
        crlf = trial.replace(b"*3E\n", b"*3E\r\n", 1)                  # line ending only; a trailing space is not stripped
        status, crlf_ok = post(PORT, token, "crlf.lines", crlf, CONFIRM)
        check(status == 200, "an H record ending in CR LF is accepted")
        conflict = trial + checksummed("H,5,6000,hopdiag,3.4,8,146,0,0,0")
        status, both = post(PORT, token, "conflict.lines", conflict, CONFIRM)
        check(status == 400 and "more than one build" in both["error"], "conflicting checksum-valid H records are rejected")
        versioned = replace_h(trial, "H,4,5000,hopdiag 3.1,sim,8,146,0,0,0")
        status, from_version = post(PORT, token, "version-field.lines", versioned, CONFIRM)
        check(status == 200 and from_version["build"] == "3.1" and from_version["tool"].startswith("hopdiag/3.1/"),
              "a checksum-valid version field hopdiag 3.1 is provenance, not the build field sim")
        usb = replace_h(trial, "H,4,5000,hopdiag 3.4.1-usb,hopdiag341-usb,8,146,0,0,0")
        status, usb_result = post(PORT, token, "usb.lines", usb, CONFIRM)
        check(usb_result.get("build") == "3.4.1" and usb_result["tool"].startswith("hopdiag/3.4.1/"),
              "hopdiag 3.4.1-usb selects 3.4.1; hopdiag341-usb is not parsed as a build")
        code, report = direct(os.path.join(REPO, usb_result["tool"]), usb.decode("utf-8"))
        check(status == (200 if code == 0 else 422) and code == usb_result["exitCode"] and normalize(report) == normalize(usb_result["report"]),
              "the 3.4.1-usb selection matches direct execution of that copy")
        unknown_version = replace_h(trial, "H,4,5000,hopdiag 9.9,sim,8,146,0,0,0")
        status, not_hopdiag = post(PORT, token, "not-hopdiag.lines", unknown_version, CONFIRM)
        check(status == 400 and "not a hopdiag version" in not_hopdiag["error"] and "3.1" not in not_hopdiag["error"],
              "an unsupported version token is not sent to 3.1")
        status, legacy = post_json(PORT, token, {"lines": trial.decode("utf-8"), "confirm": CONFIRM, "filename": "hopdiag_one_trial.lines"})
        check(status == 400 and "content_b64" in legacy["error"], "decoded text in a lines field is not analyzed")

        later = open(os.path.join(DATA, "hopdiag_build_3_4.lines"), "rb").read()
        status, result34 = post(PORT, token, "hopdiag_build_3_4.lines", later, CONFIRM)
        check(status == 200 and result34["tool"].startswith("hopdiag/3.4/"), "a 3.4 token selects the 3.4 copy, not 3.1")
        code, report = direct(os.path.join(REPO, result34["tool"]), later.decode("utf-8"))
        check(normalize(report) == normalize(result34["report"]) and code == result34["exitCode"],
              "the 3.4 report matches direct execution of that copy")

        unknown = open(os.path.join(DATA, "hopdiag_build_unknown.lines"), "rb").read()
        status, bad_build = post(PORT, token, "hopdiag_build_unknown.lines", unknown, CONFIRM)
        check(status == 400 and "does not fall back to 3.1" in bad_build["error"], "an unknown build is not sent to 3.1")

        failed = bytearray(trial)
        failed[failed.find(b"*52")] = ord("0")
        status, failed_run = post(PORT, token, "bad-trial.lines", bytes(failed), CONFIRM)
        check(status == 422 and failed_run.get("ok") is False and failed_run.get("report"),
              "a nonzero analyzer exit is not a successful analysis")
        check("ANALYZER CROSS-CHECK: FAIL" in failed_run["report"], "the failed report is still returned for inspection")

        status, again = post(PORT, token, "hopdiag_one_trial.lines", trial, CONFIRM)
        check(status == 200 and again.get("ok") is True and again["crossCheck"] == result["crossCheck"],
              "a refused or failed log does not break the next analysis")
    finally:
        stop(proc)

    empty = tempfile.mkdtemp(prefix="hdng-no-analyzer-")
    root2 = tempfile.mkdtemp(prefix="hdng-analyze-down-")
    proc, token, _page = start(PORT + 1, root2, {"HDNG_HOPDIAG_ROOT": empty})
    try:
        status, down = post(PORT + 1, token, "hopdiag_one_trial.lines", trial, CONFIRM)
        check(status == 503 and trial_sha in down["error"] and "not available" in down["error"],
              "a missing analyzer names the capture hash and stays an error")
        status, down2 = post(PORT + 1, token, "hopdiag_one_trial.lines", trial, CONFIRM)
        check(status == 503 and "not available" in down2["error"], "the failed service still answers a second request")
    finally:
        stop(proc)
    print("HOPDIAG LOG ANALYSIS " + ("PASSED" if fails == 0 else "FAILED"))
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
