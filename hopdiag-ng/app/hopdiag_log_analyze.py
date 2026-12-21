#!/usr/bin/env python3
"""Run an existing hopdiag host analyzer on a capture the operator already has.

The original file bytes are hashed and, when a store directory is given, written
unchanged. A binary .raw file is not decoded into the text analyzer. The build
token is taken only from a checksum-valid H record. Nothing here defaults to 3.1.

This module is the localhost integration. It is not a hosted service.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
import threading
import time

CONFIRM = "I authorize analysis of this capture"
TEXT_SUFFIXES = {".lines", ".log", ".txt"}
_VERSION = re.compile(r"^hopdiag(?: (3\.4\.1|3\.4|3\.3|3\.2|3\.1|3\.0)(-usb)?)?$")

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
     "note": "The version token 3.4-usb selects this copy. f35sr_analyze.py is not the 3.3 or 3.4.1 script."},
    {"build": "3.4.1", "hd": "hopdiag/3.4.1/tools/hopdiag_host/f35hd_analyze.py",
     "sr": "hopdiag/3.4.1/tools/hopdiag_host/f35sr_analyze.py",
     "note": "The version token 3.4.1-usb selects this copy. f35sr_analyze.py is passed --full-ident."},
)
FAMILIES = {row["build"] for row in SUPPORTED}
ALIASES = {"3.4-usb": "3.4", "3.4.1-usb": "3.4.1"}
EXACT_TOKENS = FAMILIES | set(ALIASES)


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
        "deployment": "localhost-python",
        "hosted": False,
        "identical_f35hd_copies": [group for group in same.values() if len(group) > 1],
        "builds": rows,
        "hardware_validated": False,
        "sends_commands": False,
    }


def analyze_capture(content, confirm, filename, preserve_dir=None, timeout_s=180, cancel=None, deployment="localhost-python"):
    if confirm != CONFIRM:
        raise AnalyzeError("explicit authorization required. Type exactly: %s" % CONFIRM)
    if not isinstance(content, (bytes, bytearray)):
        raise AnalyzeError("submit the original file bytes. Decoded text is not accepted.")
    content = bytes(content)
    if not content:
        raise AnalyzeError("the file is empty")
    digest = hashlib.sha256(content).hexdigest()
    preserved = _preserve(preserve_dir, digest, content) if preserve_dir else None
    try:
        kind, text = _classify(filename, content, digest)
        build = _select_build(text, digest)
        row = next(item for item in SUPPORTED if item["build"] == build)
        root = repo_root()
        hd_path = os.path.join(root, row["hd"])
        if not os.path.isfile(hd_path):
            raise AnalyzeError(
                "analyzer for build %s is not available (%s). Capture SHA-256 %s. The original bytes were not modified."
                % (build, row["hd"], digest),
                503,
            )
        if cancel and cancel():
            raise AnalyzeError("analysis cancelled before it started. The original file was not modified.", 499)
        working, newline_added = _working_text(text)
        hd = _run_hd(hd_path, working, timeout_s, cancel)
        sr = None
        if row["sr"] and _wants_sr(text):
            if cancel and cancel():
                raise AnalyzeError("analysis cancelled. The original file was not modified.", 499)
            sr_path = os.path.join(root, row["sr"])
            if not os.path.isfile(sr_path):
                raise AnalyzeError(
                    "retain-one analyzer for build %s is not available (%s). Capture SHA-256 %s."
                    % (build, row["sr"], digest),
                    503,
                )
            sr = _run_sr(sr_path, working, full_ident=build == "3.4.1", timeout_s=timeout_s, cancel=cancel)
        cross = next((line for line in hd["report"].splitlines() if line.startswith("ANALYZER CROSS-CHECK:")), None)
        ok = hd["exitCode"] == 0 and (sr is None or sr["exitCode"] == 0)
        return {
            "ok": ok,
            "kind": kind,
            "filename": os.path.basename(filename),
            "build": build,
            "tool": row["hd"],
            "tool_sha256": _file_sha(hd_path),
            "capture_sha256": digest,
            "preserved": preserved,
            "working_copy_newline_added": newline_added,
            "exitCode": hd["exitCode"],
            "crossCheck": cross,
            "report": hd["report"],
            "stderr": hd["stderr"],
            "retain_one": sr,
            "sends_commands": False,
            "hardware_validated": False,
            "deployment": deployment,
        }
    except AnalyzeError as exc:
        if preserved:
            raise AnalyzeError("%s Preserved as %s." % (exc, preserved), exc.status) from None
        raise


def _classify(filename, content, digest):
    suffix = os.path.splitext(os.path.basename(filename).lower())[1]
    if b"\x00" in content or not _utf8(content):
        if suffix == ".raw":
            raise AnalyzeError(
                "this .raw file is binary evidence. There is no validated conversion into the text analyzer, so it was not analyzed. SHA-256 %s."
                % digest
            )
        raise AnalyzeError(
            "the file is not UTF-8 text, so it was not passed to the text analyzer. SHA-256 %s." % digest
        )
    text = content.decode("utf-8")
    if suffix == ".raw":
        if not _is_logger_text(text):
            raise AnalyzeError(
                "this .raw file is not the text logger format (timestamp plus a firmware line, or a checksummed line). It was not converted or analyzed. SHA-256 %s."
                % digest
            )
        return "text-raw", text
    if suffix in TEXT_SUFFIXES:
        return ("lines" if suffix == ".lines" else "text-log"), text
    raise AnalyzeError(
        "unsupported file type %s. Submit a .lines, .log or .txt log, or a text logger .raw. Binary .raw is refused. SHA-256 %s."
        % (suffix or "(none)", digest)
    )


def _utf8(content):
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _is_logger_text(text):
    saw = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        saw = True
        if " " in line and line[:4].isdigit():
            line = line.split(" ", 1)[1].strip()
        if line.startswith(">"):
            continue
        if "," not in line or "*" not in line:
            return False
    return saw


def _select_build(text, digest):
    found = []
    for raw in text.splitlines():
        line = _record_body(raw)
        if not line.startswith("H,"):
            continue
        reason = _checksum_status(line)
        if reason:
            raise AnalyzeError(
                "an H record %s, so its build token was not trusted. Nothing was analyzed. SHA-256 %s."
                % (reason, digest)
            )
        fields = line.split("*", 1)[0].split(",")
        if len(fields) < 5:
            raise AnalyzeError("an H record does not have a version and a build field. SHA-256 %s." % digest)
        if not _int_field(fields[1]) or not _int_field(fields[2]):
            raise AnalyzeError("an H record has a non-integer sequence or time. SHA-256 %s." % digest)
        if len(fields) >= 10 and not all(_int_field(fields[i]) for i in (7, 8, 9)):
            raise AnalyzeError("an H record has a non-integer drop, overrun or timeout counter. SHA-256 %s." % digest)
        match = _VERSION.match(fields[3].strip())
        if not match:
            raise AnalyzeError(
                "H record version %r is not a hopdiag version, so it was not used as provenance. SHA-256 %s."
                % (fields[3], digest)
            )
        if match.group(1):
            token = match.group(1) + (match.group(2) or "")
        else:
            token = fields[4].strip()
            if token not in EXACT_TOKENS:
                raise AnalyzeError(
                    "H record version is hopdiag but build field %r is not a supported build. Supported: %s. This does not fall back to 3.1. SHA-256 %s."
                    % (fields[4], ", ".join(row["build"] for row in SUPPORTED), digest)
                )
        family = ALIASES.get(token, token)
        other = fields[4].strip()
        if match.group(1) and other in EXACT_TOKENS and ALIASES.get(other, other) != family:
            raise AnalyzeError(
                "one H record names both %s and %s. SHA-256 %s." % (family, ALIASES.get(other, other), digest)
            )
        if family not in FAMILIES:
            raise AnalyzeError("unsupported build %s. This does not fall back to 3.1. SHA-256 %s." % (token, digest))
        found.append(family)
    if not found:
        raise AnalyzeError(
            "no checksum-valid hopdiag H record. Supported builds: %s. This does not fall back to 3.1. SHA-256 %s."
            % (", ".join(row["build"] for row in SUPPORTED), digest)
        )
    chosen = set(found)
    if len(chosen) != 1:
        raise AnalyzeError(
            "checksum-valid H records name more than one build (%s). SHA-256 %s."
            % (", ".join(sorted(chosen)), digest)
        )
    return chosen.pop()


def _int_field(value):
    return value.isdigit() or (value.startswith("-") and value[1:].isdigit())


def _record_body(raw):
    """Firmware record after the line ending is removed.

    CR/LF is not part of the record. No other suffix is removed: a space or
    extra digit after *HH is still part of the record and fails the checksum
    boundary check (GitHub issue #4). Takeover 379c0ac strips every surrounding
    space before the same end-of-record test; this copy does not, so a trailing
    space stays a failure. Analyzer scripts are unchanged.
    """
    if not raw or raw[0] in "#>":
        return ""
    line = raw.lstrip(" \t")
    if not line or line[0] in "#>":
        return ""
    if len(line) >= 4 and line[:4].isdigit() and " " in line[:40]:
        line = line.split(" ", 1)[1].lstrip(" \t")
    return line


def _checksum_status(line):
    """None when *HH is the end of the record and matches. Otherwise a reason.

    The only allowed suffix is the line ending, and the caller has already
    removed it. Extra bytes after the two checksum digits are not accepted.
    Reasons include the words "XOR checksum" so both fixture wordings match.
    """
    star = line.rfind("*")
    if star < 0:
        return "has no XOR checksum"
    tail = line[star + 1:]
    if len(tail) != 2:
        return "XOR checksum does not end the record"
    if any(ch not in "0123456789ABCDEFabcdef" for ch in tail):
        return "XOR checksum is not two hexadecimal digits"
    total = 0
    for ch in line[:star]:
        total ^= ord(ch)
    if tail.upper() != "%02X" % total:
        return "XOR checksum does not match"
    return None


def _xor_ok(line):
    return _checksum_status(line) is None


def _firmware_lines(text):
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] == ">":
            continue
        if " " in line and line[:4].isdigit():
            line = line.split(" ", 1)[1].strip()
        if line:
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


def _working_text(text):
    if text.endswith("\n"):
        return text, False
    return text + "\n", True


def _run_hd(script, text, timeout_s=180, cancel=None):
    with tempfile.TemporaryDirectory(prefix="hdng-log-") as folder:
        path = os.path.join(folder, "capture.lines")
        out = os.path.join(folder, "out")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        result = _spawn([os.environ.get("HDNG_PYTHON", "python3"), script, path, "--out", out, "--no-windows"], timeout_s, cancel)
        report = ""
        report_path = os.path.join(out, "report.txt")
        if os.path.isfile(report_path):
            with open(report_path, encoding="utf-8", errors="replace") as handle:
                report = handle.read()
        if not report:
            report = result.stdout or ""
        return {"exitCode": result.returncode, "report": report, "stderr": (result.stderr or "")[-2000:]}


def _run_sr(script, text, full_ident, timeout_s=180, cancel=None):
    with tempfile.TemporaryDirectory(prefix="hdng-sr-") as folder:
        path = os.path.join(folder, "capture.lines")
        csv_path = os.path.join(folder, "retain.csv")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        cmd = [os.environ.get("HDNG_PYTHON", "python3"), script, path, "--csv", csv_path]
        if full_ident:
            cmd.append("--full-ident")
        result = _spawn(cmd, timeout_s, cancel)
        return {
            "tool": os.path.relpath(script, repo_root()),
            "tool_sha256": _file_sha(script),
            "exitCode": result.returncode,
            "report": result.stdout or "",
            "stderr": (result.stderr or "")[-2000:],
        }


def _spawn(cmd, timeout_s=180, cancel=None):
    """Run an analyzer and keep reading both pipes.

    A poll loop that does not read stdout can stall the child once the pipe
    buffer fills. Reader threads drain both streams until the process exits,
    or until cancel or the deadline kills it.
    """
    if cancel is None:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=False)
        except subprocess.TimeoutExpired as exc:
            raise AnalyzeError("the analyzer did not finish within %s seconds. The original file was not modified." % timeout_s, 504) from exc
        except OSError as exc:
            raise AnalyzeError("the analyzer could not be started (%s). The original file was not modified." % exc, 503) from exc
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    except OSError as exc:
        raise AnalyzeError("the analyzer could not be started (%s). The original file was not modified." % exc, 503) from exc
    out, err = [], []

    def _drain(stream, bucket):
        try:
            bucket.append(stream.read() if stream is not None else "")
        except Exception:
            bucket.append("")

    readers = (
        threading.Thread(target=_drain, args=(proc.stdout, out), daemon=True),
        threading.Thread(target=_drain, args=(proc.stderr, err), daemon=True),
    )
    for reader in readers:
        reader.start()
    deadline = time.monotonic() + timeout_s
    try:
        while proc.poll() is None:
            if cancel():
                proc.kill()
                proc.wait(timeout=5)
                raise AnalyzeError("analysis cancelled. The original file was not modified.", 499)
            if time.monotonic() > deadline:
                proc.kill()
                proc.wait(timeout=5)
                raise AnalyzeError("the analyzer did not finish within %s seconds. The original file was not modified." % timeout_s, 504)
            time.sleep(0.05)
    finally:
        for reader in readers:
            reader.join(timeout=5)
    return subprocess.CompletedProcess(cmd, proc.returncode, out[0] if out else "", err[0] if err else "")


def _preserve(directory, digest, content):
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, digest)
    if os.path.exists(path):
        with open(path, "rb") as handle:
            existing = handle.read()
        if existing != content:
            raise AnalyzeError("a preserved file already uses SHA-256 %s but its bytes differ." % digest, 409)
    else:
        temporary = path + ".tmp"
        with open(temporary, "wb") as handle:
            handle.write(content)
        os.replace(temporary, path)
    return os.path.join("hopdiag-log-originals", digest)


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

    parser = argparse.ArgumentParser(description="Run the hopdiag analyzer selected by a checksum-valid H record.")
    parser.add_argument("log")
    parser.add_argument("--confirm", required=True)
    args = parser.parse_args()
    with open(args.log, "rb") as handle:
        body = handle.read()
    try:
        result = analyze_capture(body, args.confirm, os.path.basename(args.log))
    except AnalyzeError as exc:
        sys.stderr.write(str(exc) + "\n")
        sys.exit(exc.status if exc.status < 256 else 1)
    print(json.dumps(result, indent=1))
    sys.exit(0 if result["ok"] else (result["exitCode"] or 1))
