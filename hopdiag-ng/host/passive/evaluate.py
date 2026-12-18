"""Score a finished discovery run against the manual investigation (tests/acceptance_corpus/*/manual_findings.json).
Run AFTER the engine; the engine never reads the manual findings.

Each manual finding gets: REPRODUCED / PARTIAL / MISSED / CONTRADICTED, the engine finding(s) used, and the effort
at which the engine had it (acquisitions, instrument seconds) next to the manual effort where the recordings show it."""
from __future__ import annotations

import json


def _f(res, fid):
    return next((f for f in res["findings"] if f["id"] == fid), None)


def _effort(res, f):
    if not f:
        return None
    n = f["after_acquisitions"]
    return {"acquisitions": n, "instrument_s": round(sum(a["instrument_s"] for a in res["acquisitions"][:n]), 1)}


def check(res, m):
    k, v = m["id"], m["value"]
    if k == "M01_energy_channel":
        f = _f(res, "energy_tx_on")
        top = f and f["value"]["candidates"][0]["channel"]
        return ("REPRODUCED" if top == v["ch"] else "CONTRADICTED" if f else "MISSED"), f, "top channel %s" % top
    if k == "M02_rate":
        f = _f(res, "rate")
        r = f and f["value"].get("rate")
        return ("REPRODUCED" if r == v["rate"] else "CONTRADICTED" if r else "MISSED"), f, "rate %s" % r
    if k == "M03_address":
        f = _f(res, "check_coverage")
        cov = f and f["value"]["covered_hex"]
        return ("REPRODUCED" if cov and cov in v["onair_hex"] and len(cov) >= 10 else "MISSED"), f, "covered %s" % cov
    if k == "M04_sync_shift_artifact":
        f = _f(res, "sync_shift_artifact")
        if not f:
            return "MISSED", None, ""
        x = f["value"]
        ok = {x["configured"], x["equivalent"]} == {v["configured"], v["equivalent"]} and abs(x["shift_bits"]) == v["shift_bits"]
        return ("REPRODUCED" if ok else "PARTIAL"), f, "%s vs %s, %d bit" % (x["configured"], x["equivalent"], x["shift_bits"])
    if k == "M05_operational_channel":
        f = _f(res, "link_channel")
        c = f and f["value"]["ch"]
        return ("REPRODUCED" if c == v["ch"] else "CONTRADICTED" if f else "MISSED"), f, "ch %s" % c
    if k == "M06_fec":
        f = _f(res, "framing")
        c = _f(res, "check_coverage")
        if not f:
            return "MISSED", None, ""
        x = f["value"]
        ok = (x["coded_bytes"] == v["coded_bytes"] and x["pn9_bit_reversed"] == v["pn9_bit_reversed"]
              and x["crc_poly"] == v["crc_poly"] and x["effective_init"] == v["effective_init"])
        return ("REPRODUCED" if ok and c else "PARTIAL" if ok else "CONTRADICTED"), f, \
            "%s B, PN9 rev %s, %s, init %s, coverage %s" % (x["coded_bytes"], x["pn9_bit_reversed"], x["crc_poly"],
                                                           x["effective_init"], bool(c))
    if k == "M07_fields":
        f = _f(res, "fields")
        a = (f or {}).get("value", {}).get("assigned", {})
        ok = a.get("throttle") == [v["throttle_byte"]] and a.get("steering") == [v["steering_byte"]]
        return ("REPRODUCED" if ok else "PARTIAL" if a else "MISSED"), f, "assigned %s" % a
    if k == "M08_period":
        f = _f(res, "timing")
        p = f and f["value"]["period"]["period_us"]
        return ("REPRODUCED" if p and abs(p - v["period_us"]) <= v["tolerance_us"] else "CONTRADICTED" if p else "MISSED"), \
            f, "period %s us" % (round(p, 1) if p else None)
    if k == "M09_startup_frames":
        f = _f(res, "startup_rare_frames")
        n = len((f or {}).get("value", {}).get("frames", {}))
        return ("REPRODUCED" if n >= 1 else "MISSED"), f, "%d start-up-only frame type(s)" % n
    if k == "M10_rx_beacon":
        f = _f(res, "receiver_emission")
        if not f:
            return "MISSED", None, ""
        x = f["value"]
        idok = any(v["id_hex"] in p for p in x["plaintexts"])
        T0 = None
        st = f["statement"]
        try:
            T0 = float(st.split("frame interval ")[1].split(" ")[0])
        except Exception:
            pass
        pok = T0 is not None and abs(T0 - v["period_us"]) <= v["tolerance_us"]
        ok = x["ch"] == v["ch"] and idok
        return ("REPRODUCED" if ok and pok else "PARTIAL" if ok else "CONTRADICTED"), f, \
            "ch %s, id %s, interval %s us" % (x["ch"], idok, T0)
    if k == "M11_offchannel_copies":
        f = _f(res, "offchannel_copies")
        if not f:
            return "MISSED", None, ""
        x = f["value"]
        got = sorted(c["channel"] for c in x["copies"])
        sil = sorted(x["silent"])
        full = got == sorted(v["weak_chs"]) and set(v["silent_chs"]) <= set(sil)
        sub = set(got) <= set(v["weak_chs"]) and set(sil) <= set(v["silent_chs"]) | set()
        return ("REPRODUCED" if full else "PARTIAL" if sub and got else "CONTRADICTED"), f, \
            "copies %s, silent %s (manual: copies %s, silent %s)" % (got, sil, v["weak_chs"], v["silent_chs"])
    if k == "M12_capture_length":
        f = _f(res, "timing")
        d = _f(res, "duplicates")
        n = f and f["value"]["capture_bytes"]
        ok = n is not None and n <= v["min_capture_bytes_e7_sync"]
        return ("PARTIAL" if ok and d else "MISSED"), f, \
            "shortest block-holding capture %s bytes chosen; duplicate observability stated as UNRESOLVED (the " \
            "1312 us spacing is not known to the engine, so the 40-byte claim is not evaluated)" % n
    if k == "M13_ids":
        f = _f(res, "identities")
        rel = (f or {}).get("value", {}).get("relations", [])
        ok = any(r["relation"].startswith("bytewise sum") and sorted(r["hex"][:2]) == sorted([v["tx_bind_id"], v["rx_id"]])
                 and r["hex"][2] == v["operational_id"] for r in rel)
        return ("REPRODUCED" if ok else "PARTIAL" if rel else "MISSED"), f, "%d relation(s)" % len(rel)
    if k == "M14_inner_check":
        f = _f(res, "inner_check")
        if not f:
            return "MISSED", None, ""
        x = f["value"]
        sf = x.get("standard_form") or {}
        ok = x["hi"] == v["hi"] and x["lo"] == v["lo"] and x["crc"] == v["crc"] and sf.get("cover") == v["cover"] \
            and sf.get("init") == v["init"]
        return ("REPRODUCED" if ok else "PARTIAL"), f, "%s hi %d lo %d, standard form %s" % (x["crc"], x["hi"], x["lo"], sf)
    return "MISSED", None, "no rule"


def evaluate(res, manual):
    rows = []
    for m in manual["findings"]:
        verdict, f, detail = check(res, m)
        rows.append({"manual": m["id"], "statement": m["statement"], "verdict": verdict, "detail": detail,
                     "engine_finding": f and f["id"], "engine_label": f and f["label"],
                     "engine_effort": _effort(res, f), "manual_established": m["established"],
                     "manual_acquisitions": m.get("manual_acquisitions")})
    tally = {}
    for r in rows:
        tally[r["verdict"]] = tally.get(r["verdict"], 0) + 1
    return {"rows": rows, "tally": tally, "engine_effort": res["effort"]}


if __name__ == "__main__":
    import sys
    res = json.load(open(sys.argv[1]))
    man = json.load(open(sys.argv[2]))
    ev = evaluate(res, man)
    for r in ev["rows"]:
        print("%-26s %-12s %s" % (r["manual"], r["verdict"], r["detail"]))
    print(ev["tally"], ev["engine_effort"])
    if len(sys.argv) > 3:
        json.dump(ev, open(sys.argv[3], "w"), indent=1)
