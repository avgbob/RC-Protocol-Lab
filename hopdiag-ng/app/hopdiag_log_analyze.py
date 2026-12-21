#!/usr/bin/env python3
"""Run an existing hopdiag host analyzer on a log the operator already has.

This does not open a serial port and it does not send a firmware command.
The build token in the log chooses the script. Nothing here defaults to 3.1.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile

CONFIRM = "I authorize analysis of this capture"

# f35hd_analyze.py for 3.2, 3.3, 3.4 and 3.4.1 is one file (same SHA-256).
# Each build still resolves to the copy stored with that version.
# f35sr_analyze.py exists only from 3.3 and the three copies differ.
SUPPORTED = (
    {"build": "3.0", "hd": "hopdiag/3.0/tools/hopdiag_host/f35hd_analyze.py", "sr": None,
     "note": "Own f35hd_analyze.py. No f35sr_analyze.py in this tree."},
    {"build": "3.1", "hd": "hopdiag/3.1/tools/hopdiag_host/f35hd_analyze.py", "sr": None,
     "note": "Own f35hd_analyze.py. The separate browser proof of concept used this file only."},
    {"build": "3.2", "hd": "hopdiag/3.2/tools/hopdiag_host/f35hd_analyze.py", "sr": None,
     "note": "f35hd_analyze.py matches the 3.3, 3.4 and 3.4.1 copies byte for byte. No retain-one analyzer."},
    {"build": "3.3", "hd": "hopdiag/3.3/tools/hopdiag_host/f35hd_analyze.py",
     "sr": "hopdiag/3.3/tools/hopdiag_host/f35sr_analyze.py",
     "note": "f35sr_analyze.py runs only when the log is mode S or contains a D record."},
    {"build": "3.4", "hd": "hopdiag/3.4/tools/hopdiag_host/f35hd_analyze.py",
     "sr": "hopdiag/3.4/tools/hopdiag_host/f35sr_analyze.py",
     "note": "Includes the 3.4-usb build token. f35sr_analyze.py is not the 3.3 or 3.4.1 script."},
    {"build": "3.4.1", "hd": "hopdiag/3.4.1/tools/hopdiag_host/f35hd_analyze.py",
     "sr": "hopdiag/3.4.1/tools/hopdiag_host/f35sr_analyze.py",
     "note": "f35sr_analyze.py is the only copy with --full-ident. It is passed that flag."},
)
ALIASES = {"3.4-usb": "3.4"}
_BUILD_TOKENS = tuple(sorted({row["build"] for row in SUPPORTED} | set(ALIASES), key=len, reverse=True))


class AnalyzeError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def repo_root():
    override = os.environ.get("HDNG_HOPDIAG_ROOT")
    if override:
        return override
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def compatibility():
    root = repo_root()
    rows = []
    for row in SUPPORTED:
        item = dict(row)
        item["hd_sha256"] = _file_sha(os.path.join(root, row["hd"]))
        item["sr_sha256"] = _file_sha(os.path.join(root, row["sr"])) if row["sr"] else None
        item["present"] = item["hd_sha256"] is not None
        rows.append(item)
    same = {}
    for item in rows:
        if item["hd_sha256"]:
            same.setdefault(item["hd_sha256"], []).append(item["build"])
    return {
        "authorization": CONFIRM,
        "default_build": None,
        "identical_f35hd_copies": [group for group in same.values() if len(group) > 1],
        "builds": rows,
        "hardware_validated": False,
        "sends_commands": False,
    }


def analyze_capture(text, confirm):
    if confirm != CONFIRM:
        raise AnalyzeError("explicit authorization required. Type exactly: %s" % CONFIRM)
    if not isinstance(text, str) or not text.strip():
        raise AnalyzeError("no capture text was submitted")
    raw = text if text.endswith("\n") else text + "\n"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    build = _select_build(text, digest)
    row = next(item for item in SUPPORTED if item["build"] == build)
    root = repo_root()
    hd_path = os.path.join(root, row["hd"])
    if not os.path.isfile(hd_path):
        raise AnalyzeError(
            "analyzer for build %s is not available (%s). Capture SHA-256 %s is unchanged. Nothing was sent to a module."
            % (build, row["hd"], digest),
            503,
        )
    hd = _run_hd(hd_path, raw)
    sr = None
    if row["sr"] and _wants_sr(text):
        sr_path = os.path.join(root, row["sr"])
        if not os.path.isfile(sr_path):
            raise AnalyzeError(
                "retain-one analyzer for build %s is not available (%s). Capture SHA-256 %s is unchanged."
                % (build, row["sr"], digest),
                503,
            )
        sr = _run_sr(sr_path, raw, full_ident=build == "3.4.1")
    cross = next((line for line in hd["report"].splitlines() if line.startswith("ANALYZER CROSS-CHECK:")), None)
    return {
        "build": build,
        "tool": row["hd"],
        "tool_sha256": _file_sha(hd_path),
        "capture_sha256": digest,
        "exitCode": hd["exitCode"],
        "crossCheck": cross,
        "report": hd["report"],
        "stderr": hd["stderr"],
        "retain_one": sr,
        "sends_commands": False,
        "hardware_validated": False,
    }


def _select_build(text, digest):
    found = []
    for line in _firmware_lines(text):
        if not line.startswith("H,"):
            continue
        fields = line.split("*", 1)[0].split(",")
        if len(fields) < 5:
            continue
        token = _token(fields[4]) or _token(fields[3])
        if token:
            found.append(token)
    if not found:
        raise AnalyzeError(
            "no firmware build token on an H line. Supported tokens: %s. This does not fall back to 3.1. Capture SHA-256 %s."
            % (", ".join(row["build"] for row in SUPPORTED), digest)
        )
    chosen = {ALIASES.get(token, token) for token in found}
    if len(chosen) != 1:
        raise AnalyzeError(
            "the log names more than one firmware build (%s). Name one build. Capture SHA-256 %s."
            % (", ".join(sorted(chosen)), digest)
        )
    return chosen.pop()


def _token(value):
    value = value.strip()
    if value in ALIASES or value in {row["build"] for row in SUPPORTED}:
        return value
    for token in _BUILD_TOKENS:
        if token in value.split():
            return token
    return None


def _firmware_lines(text):
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] == ">":
            continue
        if " " in line and line[:4].isdigit():
            line = line.split(" ", 1)[1]
        yield line


def _wants_sr(text):
    for line in _firmware_lines(text):
        if line.startswith("D,"):
            return True
        if line.startswith("C,"):
            fields = line.split("*", 1)[0].split(",")
            if len(fields) > 3 and fields[3] == "9":
                return True
    return False


def _run_hd(script, text):
    with tempfile.TemporaryDirectory(prefix="hdng-log-") as folder:
        path = os.path.join(folder, "capture.lines")
        out = os.path.join(folder, "out")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        try:
            result = subprocess.run(
                [os.environ.get("HDNG_PYTHON", "python3"), script, path, "--out", out, "--no-windows"],
                capture_output=True, text=True, timeout=60, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AnalyzeError("the analyzer did not finish within 60 seconds. The capture was not modified.", 504) from exc
        except OSError as exc:
            raise AnalyzeError("the analyzer could not be started (%s). The capture was not modified." % exc, 503) from exc
        report = ""
        report_path = os.path.join(out, "report.txt")
        if os.path.isfile(report_path):
            with open(report_path, encoding="utf-8", errors="replace") as handle:
                report = handle.read()
        if not report:
            report = result.stdout or ""
        return {"exitCode": result.returncode, "report": report, "stderr": (result.stderr or "")[-2000:]}


def _run_sr(script, text, full_ident):
    with tempfile.TemporaryDirectory(prefix="hdng-sr-") as folder:
        path = os.path.join(folder, "capture.lines")
        csv_path = os.path.join(folder, "retain.csv")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        cmd = [os.environ.get("HDNG_PYTHON", "python3"), script, path, "--csv", csv_path]
        if full_ident:
            cmd.append("--full-ident")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
        except subprocess.TimeoutExpired as exc:
            raise AnalyzeError("the retain-one analyzer did not finish within 60 seconds.", 504) from exc
        except OSError as exc:
            raise AnalyzeError("the retain-one analyzer could not be started (%s)." % exc, 503) from exc
        return {
            "tool": os.path.relpath(script, repo_root()),
            "tool_sha256": _file_sha(script),
            "exitCode": result.returncode,
            "report": result.stdout or "",
            "stderr": (result.stderr or "")[-2000:],
        }


def _file_sha(path):
    if not path or not os.path.isfile(path):
        return None
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


if __name__ == "__main__":
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(description="Run the hopdiag analyzer selected by the log's build token.")
    parser.add_argument("log")
    parser.add_argument("--confirm", required=True)
    args = parser.parse_args()
    with open(args.log, encoding="utf-8", errors="replace") as handle:
        body = handle.read()
    try:
        print(json.dumps(analyze_capture(body, args.confirm), indent=1))
    except AnalyzeError as exc:
        sys.stderr.write(str(exc) + "\n")
        sys.exit(exc.status if exc.status < 256 else 1)
