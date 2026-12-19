#!/usr/bin/env python3
"""Inventory of the REAL capture material already in this repository: one machine-readable manifest.

  build_real_corpus_manifest.py [--check]      writes / verifies hopdiag-ng/corpus/REAL_CAPTURE_MANIFEST.json

Nothing is copied or changed: the manifest points at the original files and records their SHA-256. Format detection is
by content. Directory and file names that name a protocol, chip or transmitter are recorded as UNVERIFIED LABELS and
are not used by any blind analysis. Files whose origin is not documented in the repository are marked so."""
import csv
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "host", "imports"))
import formats

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUT = os.path.join(R, "hopdiag-ng", "corpus", "REAL_CAPTURE_MANIFEST.json")
GROUPS = [
    ("hopdiag-ng/corpus/recovered_dec13/", "lab_dec13_excerpt", "13 Dec 2026 IRX4 Plus XN297Dump excerpt", "SOURCE_MANIFEST.json; RC-Protocol-Lab-hop-direction a7dd31e", "development"),
    ("hopdiag-ng/tests/acceptance_corpus/20261218_live_blind1/", "lab_live_blind1", "operator bench transcript", "local manifest.json", "development"),
    ("hopdiag-ng/tests/acceptance_corpus/20261218_rx_identity/", "lab_rx_identity", "operator bench transcripts", "local manifest.json", "development"),   # (path prefix, group id, context, provenance, split)
    ("hopdiag-ng/tests/acceptance_corpus/20261218/", "kf8xx_20261218_acceptance", "two-motor toy aircraft link, operator captures of 18 Dec 2026 with the ZBDongle-P (mpm-v2 bench firmware)", "documented in the corpus manifest.json", "development"),
    ("hopdiag-ng/tests/fixtures/hw_blind_20261218_120011/", "kf8xx_20261218_blind1", "first live blind run on the same link, 18 Dec 2026, ZBDongle-P", "documented in STATUS.md", "development"),
    ("hopdiag-ng/results/live_blind1_20261218/", "kf8xx_20261218_blind1_results", "result files of that run", "documented in STATUS.md", "development"),
    ("hopdiag-ng/tests/fixtures/", "hdng_fixtures_other", "test fixtures derived from operator captures (see each fixture's source field)", "per-file source fields; not uniform", "development"),
    ("research/F35_TIMING_CALIBRATION_20261217/data/", "f35_timing_20261217", "SAYZON F35 bridge runs (IRX4 transmit diagnostic + logic analyzer), Dec 2026", "documented in the research folder", "heldout"),
    ("research/F35_V11_V13_CONFIRMATION_RUN_20261217/raw/", "f35_confirmation_20261217", "F35 confirmation run raw record", "documented in the research folder", "heldout"),
    ("research/F35_SGF22_FINAL_20261217/records/", "f35_final_20261217", "F35 final records", "documented in the research folder", "heldout"),
    ("research/UPSTREAM_MOD4_CENSUS/NEWLY_RECOVERED_PRIMARY_CAPTURES/", "upstream_recovered", "material recovered from the upstream MultiProtocol project's public history (issues, contributor code, dumps)", "see research/UPSTREAM_MOD4_CENSUS/provenance and RAW_CAPTURE_SHA256SUMS.txt", "heldout"),
    ("research/UPSTREAM_MOD4_CENSUS/xn297dump_auto_audit/", "upstream_xn297dump_audit", "XN297Dump audit material", "see research/UPSTREAM_MOD4_CENSUS/provenance", "heldout"),
    ("hopdiag/sim_logs_3.1_to_3.4.1/", "hopdiag_sim_logs", "HOPDIAG 3.x SIMULATION logs (not captures)", "simulation output", "excluded"),
]
LABEL = re.compile(r"(?i)(sgf22|f35|kf8xx|kf80\d|xn297l?|nrf24l01|cc2500|a7105|cyrf6936|bayang|frsky|flysky|dsm|mjx|cflie)")
RECOVERY_ZIP = "SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip"
EXT = (".log", ".txt", ".csv", ".json", ".jsonl", ".gz", ".zip", ".bin", ".sal", ".sr")


def classify(path, data):
    if path.endswith(".gz"):
        try:
            data = gzip.decompress(data)
        except OSError:
            return "gzip (unreadable)", {}
        f, s = classify(path[:-3], data)
        if f == "instrument stop-only transcript":
            s.update(decompressed_sha256=hashlib.sha256(data).hexdigest(), decompressed_bytes=len(data))
        return "gzip of: " + f, s
    if path.endswith(".zip"):
        return "zip archive (members inventoried in this manifest)" if path.endswith(RECOVERY_ZIP) else "zip archive (not opened)", {}
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "binary (format not identified)", {}
    lines = text.splitlines()
    ev = [l for l in lines if l.startswith("@")]
    tr = [l for l in lines if re.match(r"\d{4}-\d\d-\d\dT[\d:.]+Z \S+ [<>M] ", l)]
    # The session-only stop transcript has two envelope lines and two command
    # lines; the normal majority heuristic would miss it.
    if len(lines) == 4 and len(tr) == 2:
        command, reply = [line.split(" ", 3)[2:] for line in tr]
        if (command == [">", "stop"] and reply[0] == "<" and
                re.fullmatch(r"@ok stop tx=\d+ rx=\d+ err=\d+", reply[1]) and
                " # session start:" in lines[0] and lines[-1].endswith(" # session end")):
            return "instrument stop-only transcript", {
                "lines": len(lines), "commands": ["stop"], "acknowledgements": [reply[1]],
                "acquisition_segments": 0, "raw": 0, "rssi": 0, "burst": 0,
                "packet_records": 0, "radio_measurements": 0}
    if tr and len(tr) > 0.5 * len(lines):
        body = [l.split(" ", 3)[3] for l in tr if l.split(" ", 3)[2] == "<"]
        return "bench transcript (utc, clock, direction, text)", _bench([l for l in body if l.startswith("@")], len(lines) - len(tr))
    if ev and len(ev) > 0.5 * max(1, len([l for l in lines if l.strip()])):
        return "bench event lines (@raw / @rssi / @burst)", _bench(ev, 0)
    if text.lstrip().startswith(("{", "[")):
        try:
            j = json.loads(text)
            return "json (%s)" % (j.get("schema") or j.get("format") or "no schema field" if isinstance(j, dict) else "list"), {}
        except ValueError:
            return "text starting like json (does not parse)", {"unparsed": True}
    if "GNU General Public License" in text[:600] or "#include" in text or "void " in text:
        return "source code text (not a capture)", {}
    parser, _ = formats.detect(text)
    if parser and parser.name in ("xn297dump-text", "xn297dump-enhanced-text"):
        norm = parser.parse(text)
        return "xn297dump text (parser: host/imports/formats.py %s)" % parser.name, norm["quality"]
    if path.endswith(".csv"):
        return "csv", {"rows": len(lines)}
    return "text (format not identified)", {}


def _bench(ev, foreign):
    raw = [l.split() for l in ev if l.startswith("@raw")]
    ok = [p for p in raw if len(p) >= 4 and p[1].isdigit() and p[2].isdigit() and re.fullmatch(r"(?:[0-9a-f]{2})+", p[3])]
    return {"raw": len(raw), "raw_parsed": len(ok), "rssi": sum(l.startswith("@rssi") for l in ev), "burst": sum(l.startswith("@burst") for l in ev),
            "channels": sorted({int(p[2]) for p in ok})[:40], "frame_bytes": sorted({len(p[3]) // 2 for p in ok})[:8],
            "has_level": any("rssi=" in " ".join(p[4:]) for p in ok), "lines_not_in_format": foreign}


def archive_items(container, standalone):
    """Inventory every member in place, with exact digest aliases to existing captures."""
    known = {}
    for item in standalone:
        if item["evidence_level"] == "decoded-payload":
            known.setdefault(item["sha256"], []).append(item["path"])
    members = []
    with zipfile.ZipFile(os.path.join(R, container["path"]), "r") as archive:
        ledger = dict((name, sha) for sha, name in
                      (line.split("  ", 1) for line in archive.read("SHA256SUMS.txt").decode().splitlines() if line.strip()))
        inventory = {row["filename"]: row for row in csv.DictReader(archive.read("capture_inventory.csv").decode().splitlines())}
        names = archive.namelist()
        assert len(set(names)) == len(names), "duplicate ZIP member names"
        assert set(ledger) == {name for name in names if name.startswith("original_uploads/")}
        for name in sorted(names):
            data = archive.read(name)
            sha = hashlib.sha256(data).hexdigest()
            original = name in ledger
            row = inventory[os.path.basename(name)] if original else None
            if original:
                assert sha == ledger[name] == row["sha256"] and len(data) == int(row["size_bytes"]), name
            source_class = row["classification"] if row else "archive documentation or ledger"
            fmt, quality = "archive metadata", {}
            if original:
                fmt = "unsupported or non-capture"
                if source_class != "analysis or embedded notes":
                    parser, _ = formats.detect(data.decode("utf-8", errors="replace"))
                    if parser:
                        norm = parser.parse(data.decode("utf-8", errors="replace"))
                        fmt = "xn297dump text (parser: host/imports/formats.py %s)" % parser.name
                        quality = norm["quality"]
            is_capture = fmt.startswith("xn297dump") and quality.get("parsed", 0) > 0
            matches = sorted(known.get(sha, []))
            path = container["path"] + "::" + name
            source = dict(container["source"], archive_path=container["path"], archive_sha256=container["sha256"],
                          member=name, member_sha256=sha, ledger_verified=original)
            members.append({"path": path, "sha256": sha, "bytes": len(data), "format": fmt, "content": quality,
                            "evidence_level": "decoded-payload" if is_capture else "unclassified",
                            "is_capture": is_capture, "group": "upstream_recovery_archive_members", "split": "development",
                            "context": "issue #1196 recovery ZIP; source classification: " + source_class,
                            "provenance": "original archive member; " + ("SHA256SUMS.txt and capture_inventory.csv verified" if original else "archive supporting metadata"),
                            "unverified_labels": container["unverified_labels"] if original else [],
                            "source": source, "license": container["license"], "source_class": source_class,
                            "duplicate_of": matches, "new_to_payload_corpus": is_capture and not matches})
    return members


def build():
    files = dict((line.split("\t", 1)[1], line.split()[0]) for line in subprocess.run(["git", "ls-files", "--eol"], cwd=R, capture_output=True, text=True, check=True).stdout.splitlines() if "\t" in line)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=R, capture_output=True, text=True).stdout.strip()
    provenance = {}
    provenance_path = os.path.join(R, "research/UPSTREAM_MOD4_CENSUS/provenance/SOURCE_PROVENANCE.md")
    for line in open(provenance_path, encoding="utf-8"):
        cells = line.split("|")
        if len(cells) > 5 and cells[4].strip().startswith("https://"):
            provenance[cells[2].strip()] = cells[4].strip()
    items = []
    for f in sorted(files):
        g = next((x for x in GROUPS if f.startswith(x[0])), None)
        if not g or not f.endswith(EXT):
            continue
        data = open(os.path.join(R, f), "rb").read()
        if files[f] == "i/lf":
            data = data.replace(b"\r\n", b"\n")
        fmt, summ = classify(f, data)
        digest = hashlib.sha256(data).hexdigest()
        level = ("decoded-payload" if fmt.startswith("xn297dump") else
                 "post-sync-demodulated-bytes" if summ.get("raw") and "bench" in fmt else
                 "energy-or-instrument-events" if "bench" in fmt else
                 "instrument-control-only" if "instrument stop-only transcript" in fmt else "unclassified")
        url = provenance.get(digest[:16])
        source = {"repository": "avgbob/rc-protocol-lab", "path": f, "upstream_url": url}
        if g[1] == "lab_dec13_excerpt":
            source.update(origin_repository="RC-Protocol-Lab-hop-direction", origin_commit="a7dd31e",
                          origin_path="tests/fixtures/" + ("MANIFEST.json" if f.endswith("SOURCE_MANIFEST.json") else os.path.basename(f)))
        items.append({"path": f, "sha256": digest, "evidence_level": level, "bytes": len(data), "format": fmt, "content": summ,
                      "group": g[1], "context": g[2], "provenance": g[3], "split": g[4],
                      "is_capture": fmt.startswith(("bench", "gzip of: bench", "xn297dump text")),
                      "unverified_labels": sorted({m.lower() for m in LABEL.findall(f)}),
                      "source": source, "license": "repository LICENSE (GPL-3.0); upstream-recovered items keep their original authors' terms, see the group's provenance folder"})
    container = next(i for i in items if i["path"].endswith(RECOVERY_ZIP))
    members = archive_items(container, items)
    container["content"] = {"members": len(members), "original_uploads": sum(i["source"]["ledger_verified"] for i in members),
                            "parseable_members": sum(i["is_capture"] for i in members),
                            "new_parseable_members": sum(i["new_to_payload_corpus"] for i in members),
                            "duplicate_members": sum(bool(i["duplicate_of"]) for i in members)}
    items.extend(members)
    by = {}
    for i in items:
        b = by.setdefault(i["group"], {"files": 0, "captures": 0, "split": i["split"], "formats": {}})
        b["files"] += 1
        b["captures"] += i["is_capture"]
        b["formats"][i["format"]] = b["formats"].get(i["format"], 0) + 1
    return {"format": "hdng-real-capture-manifest/1", "repository": "avgbob/rc-protocol-lab",
            "note": "inventory of real material in this repository. 'development' groups were used while building the engine and cannot support a held-out claim. "
                    "DIY-Multiprotocol-TX-Module (pinned a4c78ca) contains no capture logs: only Multiprotocol/XN297Dump_nrf24l01.ino and docs/Advanced_XN297Ldump.md.",
            "hash_basis": "Repository bytes; LF-index text normalized for Windows checkout CRLF conversion. ZIP member hashes cover exact uncompressed member bytes; :: separates container and member.", "generated_at_commit_parent": head, "groups": by, "items": items}


if __name__ == "__main__":
    m = build()
    if "--check" in sys.argv:
        old = json.load(open(OUT, encoding="utf-8"))
        a = {i["path"]: i for i in old["items"]}
        b = {i["path"]: i for i in m["items"]}
        diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        print("manifest check: %d items, %d changed or missing %s" % (len(b), len(diff), diff[:5]))
        sys.exit(1 if diff else 0)
    json.dump(m, open(OUT, "w", encoding="utf-8"), indent=1)
    print("items %d, captures %d" % (len(m["items"]), sum(i["is_capture"] for i in m["items"])))
    for g, b in m["groups"].items():
        print("  %-34s %-12s files %3d captures %3d %s" % (g, b["split"], b["files"], b["captures"], dict(sorted(b["formats"].items(), key=lambda x: -x[1])[:3])))
