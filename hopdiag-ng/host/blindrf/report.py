"""Text summary and freezing of a blind run. No known-protocol matching happens here: comparison with any known
system is a separate, later step against the frozen files."""
from __future__ import annotations

import hashlib
import json
import os
import stat


def _f(v, nd=1):
    return "-" if v is None else (("%." + str(nd) + "f") % v if isinstance(v, float) else str(v))


def to_text(r):
    st = r["stages"]
    L = ["-" * 72, "HOPDIAG-NG BLIND DISCOVERY (transmitter-agnostic, receive-only)",
         "Supplied: %s" % r["supplied"],
         "Instruments: %s" % ", ".join("%s (%s)" % (i["id"], " ".join("%s=%s" % kv for kv in i["info"].items()
                                                                       if kv[0] in ("dev", "sniffer"))) for i in r["instruments"]),
         "Outcome: %s" % r.get("outcome", "stopped before completion"), ""]
    s1 = st.get("S1_survey")
    if s1:
        L.append("S1 energy (TX off -> on, 1 MHz grid): %d candidate channel(s): %s" % (
            len(s1["candidates"]), ", ".join("%d(+%ddB)" % (c["channel"], c["rise_db"]) for c in s1["candidates"][:20])))
    s2 = st.get("S2_traces")
    if s2:
        L.append("S2 bursts: confirmed %s; energy only (no repeated bursts): %s" % (s2["confirmed"], s2["energy_only_not_confirmed"]))
        if s2.get("adjacent_leakage_set_aside"):
            L.append("   set aside as adjacent-channel leakage: %s" % {c: "of ch %s, %s dB weaker" % (v["neighbour"], v["level_db_below"])
                                                                    for c, v in s2["adjacent_leakage_set_aside"].items()})
        L.append("   burst length median %s us; repeat period from energy %s" % (
            _f(s2["burst_us_median_all"]),
            "%s us (se %s)" % (_f(s2["repeat_period_energy"]["period_us"]), _f(s2["repeat_period_energy"]["se_us"], 2))
            if s2.get("repeat_period_energy") else "-"))
        oe = s2.get("order_energy")
        if oe:
            L.append("   order from energy: %s %s" % (oe["label"], oe.get("order_cyclic") or ""))
        weak = {c: v["weaker_bursts"] for c, v in s2["per_channel"].items() if v.get("weaker_bursts")}
        if weak:
            c, w = next(iter(weak.items()))
            L.append("   weaker second population on %d channel(s), e.g. ch %s: %d bursts at %s dBm, %s us after a "
                     "primary burst (not decoded)" % (len(weak), c, w["count"], _f(w["level_dbm_median"]),
                                                    _f(w["delay_after_primary_us_median"])))
    s3 = st.get("S3_bandwidth")
    if s3:
        L.append("S3 occupied width (-10 dB, coarse): %s MHz around %s MHz [%s]" % (
            _f(s3.get("width_10db_mhz"), 2), _f(s3.get("centre_mhz"), 3), s3.get("label")))
    s4 = st.get("S4_phy_search")
    if s4:
        L.append("S4 PHY search (planner, %d test(s)):" % len(s4["tests"]))
        for t in s4["tests"]:
            L.append("   %-6s %-5s ch %-3s %5s captures (%s structured/s) -> %s" % (
                t["test"][0], t["test"][1], t["channel"], t["captures"], t.get("structured_per_s", "-"),
                ("%s: %s" % (t.get("classification"), t.get("error"))) if t["device"] != "completed" else
                ("POSITIVE" if t.get("positive") else "negative") + " [%s]" % t.get("classification", "")))
            rs = t.get("rssi") or {}
            if rs.get("structured", {}).get("n"):
                L.append("          RSSI structured median %s dBm (p10 %s), other median %s dBm%s" % (
                    rs["structured"]["median"], rs["structured"]["p10"], rs["other"]["median"],
                    ("; " + "; ".join(rs["flags"])) if rs.get("flags") else ""))
        if s4.get("sync_comparison"):
            sc = s4["sync_comparison"]
            L.append("   sync comparison by structured yield: %s %s/s vs %s %s/s -> %s" % (
                sc["first"]["test"][0], sc["first"]["structured_per_s"], sc["second"]["test"][0],
                sc["second"]["structured_per_s"], sc["chosen"][0]))
        post = sorted(s4["posterior"].items(), key=lambda kv: -kv[1])[:4]
        L.append("   posterior: %s" % ", ".join("%s %.3f" % kv for kv in post))
    s5 = st.get("S5_framing")
    if s5:
        L.append("S5 framing: %s" % s5["label"])
        L.append("   rate %s (acquired with %s on ch %s)" % (s5["rate_hypothesis"], s5["acquired_with"], s5["channel"]))
        if "address" in s5:
            L.append("   XN297 address %s enhanced=%s scrambled=%s, %d frames (chance level %s)" % (
                s5["address"], s5["enhanced"], s5["scrambled"], s5["frames"], s5["chance_level_frames"]))
        if "constant_prefix_hex" in s5:
            L.append("   constant bits after the preamble: %d (%s...)" % (s5["constant_prefix_bits"], s5["constant_prefix_hex"]))
            if s5.get("alignments") and len(s5["alignments"]) > 1:
                L.append("   same packet at other bit alignments: %s" % [(a["shift_bits"], a["count"]) for a in s5["alignments"][1:]])
            p = s5["periodicity"]
            L.append("   repeating-code test: %s (by lag %s)" % ("SPREADING SUSPECTED, period %s" % p["period_bits"]
                                                                 if p["spread_spectrum_suspected"] else "no", p["by_lag"]))
        if s5.get("crc_search"):
            cs = s5["crc_search"]
            L.append("   CRC search: %d distinct frames, %d configurations tried, alpha %s" % (
                cs["distinct_frames"], cs["cells_tried"], cs["alpha"]))
        if s5.get("cell"):
            c = s5["cell"]
            L.append("   accepted: %s init %s, %s, coverage from bit %+d for %d bits, %d/%d distinct frames close "
                     "(chance %.2g, p after correction %.2g)%s" % (
                         c["crc"], c["init"], c["transform"], c["start_rel_bits"], c["covered_bits"],
                         c["distinct_frames_closing"], c["distinct_frames"], c["expected_by_chance"],
                         c["p_after_bonferroni"],
                         "; equivalent: %s" % c["equivalent_configurations"] if c["equivalent_configurations"] else ""))
        fi = s5.get("family_interpretation") or {}
        if fi.get("tested"):
            L.append("   family test XN297: %s" % ("consistent: address %s enhanced=%s scrambled=%s, %d frames (chance %s)" % (
                fi["address"], fi["enhanced"], fi["scrambled"], fi["frames"], fi["chance_level_frames"])
                if fi["positive"] else "negative"))
        if s5.get("other_frame_types"):
            L.append("   " + s5["other_frame_types"])
    s6 = st.get("S6_membership")
    if s6:
        L.append("S6 channels carrying the frames: %s [%s]" % (s6["members"], s6["label"]))
    s7 = st.get("S7_timing")
    if s7:
        p = s7.get("repeat_period_decoded")
        L.append("S7 repeat period (decoded): %s" % ("%s us, se %s us, %d channel(s)" % (
            _f(p["period_us"], 2), _f(p["se_us"], 3), p["channels"]) if p else "-"))
        if s7.get("slot_us_if_one_dwell_per_tour"):
            L.append("   slot if each channel is visited once per period: %s us" % s7["slot_us_if_one_dwell_per_tour"])
        o = s7.get("order_decoded")
        if o:
            L.append("   order: %s %s" % (o["label"], o.get("order_cyclic") or ""))
    s8 = st.get("S8_fields")
    if s8 and s8.get("bytes"):
        L.append("S8 bytes of %d CRC-valid frames (from the start of the covered bits):" % s8["frames"])
        L.append("   " + " ".join("%d:%s" % (b["byte"], {"constant": "C", "counter_like": "N", "discrete": "D",
                                                          "varying": "V"}[b["kind"]]) for b in s8["bytes"]))
        L.append("   (C constant, N counter-like, D few values, V varying); length-field candidates: %s" %
                 s8["length_field_candidates"])
    L.append("")
    L.append("Next (deterministic planner / missing capabilities):")
    for n in st.get("S9_next", []):
        L.append("   - %s%s" % (n["acquisition"], " [needs: %s]" % n["capability_needed"] if n.get("capability_needed")
                                 else " (%s)" % n["how"] if n.get("how") else ""))
    L.append("-" * 72)
    return "\n".join(L)


def staged_text(r):
    st = r["states"]
    L = ["=" * 72, "HOPDIAG-NG STAGED BLIND VALIDATION (receive-only; nothing about the transmitter supplied)",
         "Outcome: %s" % r.get("outcome"), "Elapsed %s s; operator interventions %d" % (
             r.get("elapsed_s"), len(r.get("operator_interventions", []))), ""]
    b0 = st.get("B0_baseline")
    if b0:
        L.append("B0 BASELINE (TX off, RX off): %s channels; busiest %s" % (
            b0["channels"], ", ".join("%d(%.1f%%)" % (x["ch"], 100 * x["busy"]) for x in b0["busiest"][:5])))
        L.append("   readback: %s" % b0.get("readback"))
    for key, title in (("B1_tx_only", "B1 TRANSMITTER ON, RECEIVER OFF"), ("B3_link", "B3 ESTABLISHED LINK, CONTROLS AT REST")):
        v = st.get(key)
        if v and "stages" in v:
            v = dict(v, instruments=v.get("instruments", []))
            L.append(title)
            L += ["   " + x for x in to_text(v).splitlines()[2:]]
    b2 = st.get("B2_binding")
    if b2:
        L.append("B2 RECEIVER POWER-UP / BINDING")
        if b2.get("watched"):
            L.append("   watched ch %s with %s" % (b2["watched"]["channel"], b2["watched"]["configuration"]))
            for sg in b2.get("timeline_segments", []):
                L.append("   s %4d..%-4d %s" % (sg["from_s"], sg["to_s"], sg["per_s"]))
            ns = b2.get("new_structure_on_watched_channel")
            if ns:
                L.append("   other captures: %d, structured %s, prefix %s, CRC %s" % (
                    ns["captures"], ns["structured"], ns.get("constant_prefix_hex"),
                    [(c["crc"], c["init"], c["transform"]) for c in ns.get("crc_accepted", [])]))
        L.append("   survey after power-up: %s" % [c["channel"] for c in b2["survey_after"]["candidates"]])
    b1r = st.get("B1r_restart")
    if b1r:
        L.append("B1r TARGETED TRANSMITTER RESTART (planner request): %s" % b1r.get("decision"))
        w = b1r.get("watch")
        if w:
            L.append("   %s, first family capture %s s after the recording started" % (w["configuration"], w.get("first_family_capture_s")))
            for sg in w.get("timeline_segments", []):
                L.append("   s %4d..%-4d %s" % (sg["from_s"], sg["to_s"], sg["per_s"]))
            nb = w.get("not_as_before")
            if nb:
                L.append("   not as before: %d captures, structured %s, prefix %s, CRC %s" % (
                    nb["captures"], nb["structured"], nb.get("constant_prefix_hex"),
                    [(c["crc"], c["init"], c["transform"]) for c in nb.get("crc_accepted", [])]))
        if b1r.get("energy"):
            L.append("   energy from power-on: %s" % b1r["energy"])
    b4 = st.get("B4_guided")
    if b4:
        L.append("B4 GUIDED CONTROLS")
        if b4.get("done") is False:
            L.append("   not run: %s" % b4["reason"])
        else:
            L.append("   channel %s; eligible because: %s" % (b4["channel"], b4.get("eligibility")))
            fh = b4.get("framing_hypotheses_with_guided_frames")
            if fh:
                L.append("   framing hypotheses with the guided frames: %s (%d distinct frames, %d configurations)" % (
                    fh["result"], fh["distinct_frames"], fh["configurations_tried"]))
                for c in fh.get("accepted", [])[:1]:
                    L.append("      %s init %s %s from bit %+d for %d bits, %d/%d frames" % (
                        c["crc"], c["init"], c["transform"], c["start_rel_bits"], c["covered_bits"],
                        c["distinct_frames_closing"], c["distinct_frames"]))
            for x in b4["steps"]:
                if x.get("skipped"):
                    L.append("   %-13s skipped" % x["step"])
                    continue
                if "bits" not in x:
                    continue
                bt = x["bits"] or {}
                by = x.get("bytes") or {}
                L.append("   %-13s %4d frames  new bit ranges %s%s%s" % (
                    x["step"], x["frames"], bt.get("new_in_this_step"),
                    ("  new bytes %s" % ", ".join("%d:%s..%s(rest %s)" % (c["byte"], c["min"], c["max"], "/".join(c["rest"]))
                                                  for c in by.get("changed", []) if not c["carried_over_from_previous_step"]))
                    if by else "",
                    "  [%s]" % x["operator_label"] if x.get("operator_label") else ""))
            if b4.get("bits_changing_with_every_control"):
                L.append("   bits changing with every control: %s -> %s" % (
                    b4["bits_changing_with_every_control"]["ranges"], b4["bits_changing_with_every_control"]["hypothesis"]))
    m = r.get("metrics", {})
    L.append("")
    L.append("Metrics: %s" % m)
    errs = [a for a in r["acquisitions"] if a["outcome"] != "completed"]
    if errs:
        L.append("Instrument refusals / errors (hardware or link, NOT decoding failures):")
        for a in errs:
            L.append("   %s %s %s: %s -> %s" % (a["id"], a.get("state"), a.get("failed_command"), a.get("error_class"), a.get("error")))
    L.append("=" * 72)
    return "\n".join(L)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def freeze(folder, exclude=("FREEZE.txt",)):
    """SHA-256 of every file in the run folder, written to FREEZE.txt; files then made read-only. Later comparison
    with known systems must cite these hashes and must not rewrite these files."""
    rows = []
    for root, _, files in os.walk(folder):
        for n in sorted(files):
            if n in exclude:
                continue
            p = os.path.join(root, n)
            rows.append("%s  %s" % (sha256(p), os.path.relpath(p, folder).replace(os.sep, "/")))
    fp = os.path.join(folder, "FREEZE.txt")
    with open(fp, "x", encoding="utf-8") as f:
        f.write("Blind result frozen before any model-specific research or algorithm change.\n")
        f.write("Verify: every hash below must still match.\n\n")
        f.write("\n".join(rows) + "\n")
    for root, _, files in os.walk(folder):
        for n in files:
            p = os.path.join(root, n)
            os.chmod(p, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    return fp, len(rows)


def dump(path, obj):
    with open(path, "x", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, default=lambda o: list(o) if isinstance(o, (set, tuple)) else str(o))
