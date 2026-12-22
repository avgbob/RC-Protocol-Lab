#!/usr/bin/env python3
"""Check the independent SGF22-F35 reference (sgf22_f35_reference.py) against every observation in
research/F35_SGF22_FINAL_20261217/EVIDENCE_MATRIX_FINAL_20261217.csv: the flight-address CRC byte, the hop row and,
where one was observed, the traversal (the four channels in order): "traversal" for a stock transmitter observed
directly, "traversal_preferred" for the order a receiver accepted in the recovery experiments (behavioural evidence;
statuses "preferred…"). PARTIAL, UNRESOLVED, INCONCLUSIVE and untested rows are not counted. Rows without an observation of a field are not
counted for it. Prints one line per check and a summary; exit 1 on any disagreement.
    python3 check_against_evidence.py"""
import csv, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sgf22_f35_reference import derive  # noqa: E402

CSV = HERE.parents[1] / "research/F35_SGF22_FINAL_20261217/EVIDENCE_MATRIX_FINAL_20261217.csv"


def chans(text):
    out = []
    for t in text.replace("/", "-").split("-"):
        t = t.strip()
        if t.isdigit(): out.append(int(t))
    return out


def main():
    rows = list(csv.DictReader(open(CSV, newline="", encoding="utf-8")))
    n = bad = 0; per = {"crc": [0, 0], "row": [0, 0], "traversal": [0, 0], "traversal_preferred": [0, 0]}
    for r in rows:
        try:
            ident = bytes.fromhex(r["identity"].replace(" ", ""))
        except ValueError:
            continue
        if len(ident) != 3:
            continue
        d = derive(*ident)
        checks = []
        if r.get("flight_address_crc8", "").strip():
            checks.append(("crc", f"{d['addr'][4]:02X}", r["flight_address_crc8"].strip().upper()))
        if r.get("row_observed", "").strip().isdigit():
            checks.append(("row", str(d["row"]), r["row_observed"].strip()))
        obs = chans(r.get("traversal_preferred_or_observed", ""))
        status = r.get("traversal_status", "")
        if len(obs) == 4 and "direct" in status:                       # a stock transmitter observed directly
            checks.append(("traversal", "-".join(map(str, d["hops"])), "-".join(map(str, obs))))
        elif len(obs) == 4 and status.startswith("preferred"):         # the order a receiver accepted (behavioural)
            checks.append(("traversal_preferred", "-".join(map(str, d["hops"])), "-".join(map(str, obs))))
        for kind, mine, theirs in checks:
            ok = mine == theirs; n += 1; bad += not ok; per[kind][0] += 1; per[kind][1] += not ok
            print(f"{'OK  ' if ok else 'DIFF'} {r['entry']:6s} {r['identity']} {kind:9s} reference {mine:12s} evidence {theirs}")
    print(f"SUMMARY {n - bad} of {n} checks agree; by kind (checks, disagreements): {per}; rows {len(rows)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
