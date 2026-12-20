#!/usr/bin/env python3
"""Frozen physical regression: contributor-recorder session P050-20261220-042747 (app 0.5.0-candidate, IRX4 Plus with
hdng-rx 0.3.1, SAYZON F-35 stock transmitter). Offline checks of the corrected discovery DECISIONS against what this
session recorded. This replay cannot show that the corrected scan works on the air: the scan's captures were never
made in this session; that needs the next physical run.
  - recordings intact (index hashes; export manifest, except progress.jsonl whose user-folder name was redacted);
  - the bind channel was busy in every baseline (ambient 2.4 GHz traffic): the energy ranking left it out, and the
    corrected scan order keeps every channel 0..84 with the energy-ranked ones first (priority, not elimination);
  - nine CRC-valid frames of the operational identity 550800b1fd are in the evidence recordings A073 (3), A074 (3),
    A075 (2), A084 (1); re-analysing the evidence recordings as they arrive promotes the session at A073;
  - the channel-39 recordings: every reception above the RPD level, few carry the identity, fewer close the check
    (consistent with reception off the link's own channels and other strong emitters; not evidence of a firmware fault).
No value from this session is used by the discovery code."""
import hashlib
import json
import os
import sys

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
S = os.path.join(H, "..", "tests", "fixtures", "c1_hw_20261219", "P050-20261220-042747")
for d in ("passive", "blindrf", "xn297probe", "hdcoll", "instruments"):
    sys.path.insert(0, os.path.join(H, d))
import analysis as an  # noqa: E402
import extra_stages as X  # noqa: E402
import xn297_py  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg)
    fails += not ok


C = os.path.join(S, "captures")
idx = [json.loads(l) for l in open(os.path.join(C, "index.jsonl"))]
bad = [r["id"] for r in idx if hashlib.sha256(open(os.path.join(C, r["id"] + ".lines"), "rb").read()).hexdigest() != r["lines_sha256"]]
check(len(idx) == 86 and not bad, "86 recordings intact against the session index (%s)" % bad[:3])
man = [l.split("  ", 1) for l in open(os.path.join(S, "SHA256SUMS.txt")).read().splitlines() if l]
mbad = []
for h, f in man:
    rel = f.split("/", 2)[-1] if f.startswith("sessions/") else f
    pth = os.path.join(S, rel)
    if os.path.basename(f) == "progress.jsonl":
        continue
    if not os.path.isfile(pth) or hashlib.sha256(open(pth, "rb").read()).hexdigest() != h:
        mbad.append(f)
check(len(man) == 187 and not mbad, "export manifest: 187 entries, all verify except the redacted progress.jsonl (%s)" % mbad[:3])


def rssi(a, ch):
    for l in open(os.path.join(C, a + ".lines")):
        w = l.split()
        if w[:2] == ["@rssi", str(ch)]:
            return int(w[3].split("/")[0].split("=")[1]), int(w[4].split("=")[1])
    return None


base = [rssi(a, 28) for a in ("A001", "A003", "A086")]
check(all(b and b[0] > 0 for b in base), "ch 28 busy in every baseline (busy, dBm): %s" % base)
order = X.sweep_order([79, 34, 8, 37])
check(order[:4] == [79, 34, 8, 37] and sorted(order) == list(range(85)) and 28 in order,
      "scan order: energy-ranked first, every channel 0..84 kept (ch 28 included)")

A = "550800b1fd"
per, seen, promoted_at = {}, {}, None
evid = [r["id"] for r in idx if r["phase"].startswith("link_") and r["kind"] == "rxraw"]
for a in evid:
    lines = open(os.path.join(C, a + ".lines")).read().splitlines()
    caps = [c for c in an.parse_raw(lines) if "data" in c]
    for c in caps:
        if any(r["addr"] == A for r in xn297_py.probe(bytes(c["data"]), max_out=4)):
            per[a] = per.get(a, 0) + 1
    X._probe_into(seen, caps, 1_000_000, 39, a)
    sig = max(seen.items(), key=lambda kv: kv[1]["frames"], default=None)
    if promoted_at is None and sig and sig[1]["frames"] >= 3 and sig[0][1] == A:
        promoted_at = a
check(per == {"A073": 3, "A074": 3, "A075": 2, "A084": 1}, "nine CRC-valid frames of %s: %s" % (A, per))
check(promoted_at == "A073", "re-analysis as the evidence arrives promotes the session at %s" % promoted_at)
tot = rpd = near = 0
for a in ("A073", "A074", "A075"):
    for l in open(os.path.join(C, a + ".lines")):
        w = l.split()
        if not w or w[0] != "@raw" or len(w) < 4:
            continue
        d = bytes.fromhex(w[3])
        tot += 1
        rpd += "rpd=1" in l
        ad = bytes(d[4 - i] ^ xn297_py._s(True, 4 - i) for i in range(5))
        near += sum(bin(p ^ q).count("1") for p, q in zip(ad, bytes.fromhex(A))) <= 2
check(tot == 255 and rpd == tot and near < tot // 4,
      "ch 39: %d receptions, all above the RPD level, %d carry the identity (<= 2 bit errors), 8 close the check" % (tot, near))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
