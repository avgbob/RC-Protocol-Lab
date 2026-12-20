#!/usr/bin/env python3
"""Import of recordings saved by mpm-v2's browser sniffer page (tools/sniffer_web, format "# fasst-capture 2").

No contributor recording exists in the repository yet, so the fixture is built in that page's documented file layout
(header lines, @step / @system / @note / @time, @mark prompts, the bench's lines) around REAL bench lines: the @raw
captures and @rssi survey lines of the 18 Dec AUTO_SCAN_01 transcript (RECORDED, MPM-v2 bench). The file is saved as
the page saves it, a .zip holding one .txt. Checks: the format is recognised; raw captures are analysed at raw level;
every annotation (header, steps, prompts, bench answers) is kept beside the captures and is NOT read by the blind
analysis (a system name or a note never changes the findings); the original zip is stored unchanged with its hash."""
import gzip
import hashlib
import io
import json
import os
import sys
import tempfile
import zipfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", "hdcoll"), os.path.join(R, "host", "imports")]
import flow  # noqa: E402
import formats  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


src = os.path.join(R, "tests", "acceptance_corpus", "20261218", "sources", "AUTO_SCAN_01.log.gz")
raw, surv = [], []
with gzip.open(src, "rt", encoding="utf-8") as f:
    for l in f:
        p = l.rstrip("\n").split(" ", 3)
        if len(p) == 4 and p[2] == "<":
            if p[3].startswith("@raw ") and len(raw) < 60:
                raw.append(p[3])
            elif p[3].startswith("@rssi ") and len(surv) < 10:
                surv.append(p[3])


def recording(system, note, extra_header=""):
    out = ["# fasst-capture 2", "# page: 22", "# device: @ok bench=1 dev=cc2652p sniffer=13", "# radio: SAYZON P-51 (test)",
           "# system: %s" % system, "# mode: -", "# area: bench", "# notes: %s" % note, "# saved: 2026-12-19T20:00:00.000Z",
           "# browser: test" + extra_header,
           "@step 1 Survey with the transmitter off and on", "@system %s" % system, "@note %s" % note, "@time 2026-12-19T19:59:00.000Z",
           "@ok preset nrf250k", "@ok rssiscan 0 83 150 75"] + surv + ["@end rssiscan",
           "@step 2 Raw capture on the busiest channel", "@system %s" % system, "@note throttle moved once", "@time 2026-12-19T19:59:30.000Z",
           "@ok ch 50", "@ok sync=e7e7e7e7 alt=cfcfcfcf", "@mark 1200 Move THROTTLE up and hold it"] + raw[:30] + [
           "@mark 4800 THROTTLE back to rest"] + raw[30:] + ["@ok stop tx=0 rx=%d err=0" % len(raw)]
    return "\n".join(out) + "\n"


T = tempfile.mkdtemp(prefix="hdng_sniffer_")
c = ST.Store(os.path.join(T, "store")).create("sniffer import")
paths = []
for system, note in (("Sanwa", "first try"), ("FASST", "a note that must not matter")):
    text = recording(system, note)
    zp = os.path.join(T, "sanwa-%s.zip" % system)
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("sanwa-%s-2026-12-19.txt" % system, text)
    paths.append((zp, text))
parser, scores = formats.detect(paths[0][1])
check(parser and parser.name == "mpmv2-sniffer-web", "the sniffer page's file is recognised (%s)" % scores[:3])
s1 = flow.import_dump(c, paths[0][0])
s2 = flow.import_dump(c, paths[1][0])
r1, r2 = s1.load("result.json"), s2.load("result.json")
imp = os.path.join(s1.dir, "imports")
ann = json.load(open(os.path.join(imp, "annotations.json"), encoding="utf-8"))
lab = json.load(open(os.path.join(imp, "labels.json"), encoding="utf-8"))
F = {f["id"]: f for f in r1["findings"]}
q = F["import_parse"]["value"]
check(q["level"] == "raw" and q["quality"]["parsed"] == len(raw) == 60, "60 real @raw captures analysed at raw level (%s)" % q["quality"]["parsed"])
check(ann["source_header"].get("radio") == "SAYZON P-51 (test)" and ann["source_header"].get("format_version") == "2",
      "the page's header is kept (radio, format version)")
prompts = [m for m in ann["markers"] if m["kind"] == "operator prompt"]
check([p["ms"] for p in prompts] == [1200, 4800] and prompts[0]["text"].startswith("Move THROTTLE"), "operator prompts kept with their times")
check([sg["statements"].get("title") for sg in ann["segments"]] == ["Survey with the transmitter off and on", "Raw capture on the busiest channel"]
      and ann["segments"][1]["statements"].get("note") == "throttle moved once", "steps, systems and notes kept per recording, as statements")
check(ann["segments"][1]["reported"].get("ch") == "50" and "e7e7e7e7" in ann["segments"][1]["reported"].get("sync", ""),
      "the bench's acknowledged settings (channel, sync) are the tool-reported settings")
check(sum(1 for m in ann["markers"] if m["text"].startswith("@rssi")) == len(surv) > 0, "survey lines kept as annotations (%d)" % len(surv))
check(lab["original"]["sha256"] == hashlib.sha256(open(paths[0][0], "rb").read()).hexdigest() and lab["original"]["member"].endswith(".txt"),
      "the original zip is stored with its hash and the member name")
blind = lambda r: [(f["id"], f["label"], json.dumps(f["value"], sort_keys=True)) for f in r["findings"] if f["id"] != "import_parse"]  # noqa: E731
_d = [(a[0], a[2][:160], b[2][:160]) for a, b in zip(blind(r1), blind(r2)) if a != b]
check(blind(r1) == blind(r2), "the page's system name and notes do not change the blind findings %s" % _d[:2])
check(all(f.get("provenance") == "RECORDED" for f in r1["findings"]), "imported findings are RECORDED")
check(c.verify()["ok"], "collection verifies")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
