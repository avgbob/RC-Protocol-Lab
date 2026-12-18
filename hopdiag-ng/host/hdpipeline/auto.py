"""AUTO discovery of an unknown transmitter with unmodified mpm-v2 bench instruments (one or more dongles).

Generalised from Raphael Coeffic's Sanwa workflow in mpm-v2 tools/sniffer_web/index.html (transmitter off/on
differential rssiscan, channel picking by peak-level rise and local maxima, rssitrace burst timing, raw captures
after chosen sync words, guided prompts with markers) and his bench commands (docs/bench.md). Nothing about the
target is supplied: no address, packet length, channel set or protocol family.

Steps (each result keeps its raw lines and a label):
  A  survey      rssiscan with the transmitter off, then on; channels ranked by rise    -> FREQUENCY DETECTION
  B  timing      rssitrace per candidate channel: burst lengths and intervals           -> MEASURED (energy only)
  C  framing     PHY/framing hypotheses ranked by airtime/rate consistency; each tested with rxraw after that
                 family's generic sync word; frames are accepted only if their own CRC checks (frame.c) -> DECODING
  D  address     recovered from the bits of CRC-valid frames (never supplied)
  E  membership  framed rx with the recovered address on every candidate channel (parallel with several dongles)
  F  structure   slot timing per channel; channel order from a payload field whose values partition by channel
  G  report      detection vs decoding kept apart; ambiguous configurations listed; untestable families named
Energy-triggered raw capture is not used to claim packets: a capture counts only when a sync word matched AND the
decoded frame's CRC checks."""
from __future__ import annotations

import re
import statistics
import threading
import time
from collections import Counter, defaultdict

import capture_analysis as ca
import xn297_discovery as xd

# framing families testable blind with an unmodified bench: (name, preset, sync word, rate, decoder)
FAMILIES = [
    {"name": "xn297_1m", "preset": "nrf1m", "sync": "0c710f55", "rate": 1_000_000, "decoder": "xn297",
     "overhead_bytes": (4 + 3 + 2, 4 + 5 + 2 + 2), "note": "XN297 preamble is fixed for every address"},
    {"name": "xn297_250k", "preset": "xn250k", "sync": "0c710f55", "rate": 250_000, "decoder": "xn297",
     "overhead_bytes": (4 + 3 + 2, 4 + 5 + 2 + 2), "note": "XN297L at 250 kbit/s"},
    {"name": "nrf24_any", "preset": None, "sync": None, "rate": None, "decoder": None,
     "untestable": "nRF24 ShockBurst has no fixed bytes but a 1-byte 0xAA/0x55 preamble: blind raw capture would "
                   "need the address; offline search over 1-byte-sync carrier-sense captures is not implemented"},
    {"name": "cc2500_d391", "preset": "frskyd", "sync": "d391d391", "rate": 31_044, "decoder": None,
     "untestable": "decoder for blind CC2500 frames not integrated yet (frame.c supports it with known settings)"},
]


def ranked_channels(off: dict, on: dict, min_rise_db=6, min_gain=0.005):
    """Raphael's sanwaCh() generalised: busy share and peak level per channel, transmitter off vs on. Channels where
    the peak rose by >= min_rise_db (or the busy share grew by >= min_gain without a level reading), keeping only the
    local maxima within +-2 channels (a strong signal leaks into its neighbours); quiet-with-transmitter-off first."""
    out = []
    lvl = {c: v["max"] for c, v in on.items()}
    for c, v in on.items():
        o = off.get(c, {"busy": 0.0, "max": -110})
        rise, gain = v["max"] - o["max"], v["busy"] - o["busy"]
        if not (rise >= min_rise_db or (gain >= min_gain and v["max"] <= -100)):
            continue
        if not all(lvl[c] >= lvl.get(c + d, -127) for d in (-2, -1, 1, 2)):
            continue
        out.append({"channel": c, "rise_db": rise, "busy_gain": round(gain, 4), "busy_off": o["busy"],
                    "max_on": v["max"], "quiet_when_off": o["busy"] <= 0.01})
    out.sort(key=lambda x: (not x["quiet_when_off"], -x["rise_db"], -x["busy_gain"], x["channel"]))
    return out


def parse_rssiscan(lines):
    res = {}
    for l in lines:
        m = re.match(r"^@rssi (\d+) \d+ busy=(\d+)/(\d+)(?: max=(-?\d+))?", l)
        if m and int(m.group(3)):
            res[int(m.group(1))] = {"busy": int(m.group(2)) / int(m.group(3)), "max": int(m.group(4) or -110)}
    return res


def parse_bursts(lines):
    b = []
    for l in lines:
        m = re.match(r"^@burst (\d+) (\d+) max=(-?\d+)", l)
        if m:
            b.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
    return b


def burst_summary(bursts):
    if len(bursts) < 3:
        return {"bursts": len(bursts)}
    lens = [x[1] for x in bursts]
    t = [x[0] for x in bursts]
    iv = [b - a for a, b in zip(t, t[1:])]
    return {"bursts": len(bursts), "length_us_median": statistics.median(lens),
            "length_us_values": sorted(Counter(lens).most_common(4)), "interval_us_min": min(iv),
            "interval_us_median": statistics.median(iv), "level_dbm_median": statistics.median(x[2] for x in bursts)}


def family_scores(burst_info):
    """airtime consistency: packet bytes implied by the burst length at the family's bit rate must fit its framing"""
    out = []
    L = [v for v, _ in burst_info.get("length_us_values", [])]
    for f in FAMILIES:
        if f.get("untestable"):
            out.append({"family": f["name"], "score": None, "testable": False, "reason": f["untestable"]})
            continue
        fits = []
        for lus in L:
            total_bytes = lus * f["rate"] / 8e6
            payload = total_bytes - f["overhead_bytes"][1]
            fits.append(0 <= payload <= 34 and total_bytes >= f["overhead_bytes"][0])
        score = sum(fits) / len(fits) if fits else 0.0
        out.append({"family": f["name"], "score": score, "testable": True,
                    "implied_bytes": [round(l * f["rate"] / 8e6, 1) for l in L]})
    out.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0), x["family"]))
    return out


class Session:
    def __init__(self, instruments, operator, log=print):
        self.inst = instruments           # list of Mpmv2Bench adapters (passive)
        self.op = operator                # callable(text) -> None: shows an instruction, returns when done
        self.log = log
        self.result = {"steps": {}, "raw": []}

    def _collect(self, inst, setup, seconds, until=None):
        try:
            inst.cmd("stop")                       # end any earlier job, then drop what it left in the queue
        except Exception:
            pass
        time.sleep(0.05)
        while True:
            try:
                inst.b.events.get_nowait()
            except Exception:
                break
        inst.configure(setup)
        lines = []
        for ev in inst.events(seconds):
            lines.append(ev.line)
            if until and ev.line.startswith(until):
                break
        try:
            inst.cmd("stop")
        except Exception:
            pass
        self.result["raw"].append({"instrument": inst.id, "setup": setup, "lines": len(lines)})
        return lines

    def step_a_survey(self, preset="nrf1m", first=0, last=83, ms=150, dbm=85):
        i = self.inst[0]
        scan = ["preset " + preset, "rssiscan %d %d %d %d" % (first, last, ms, dbm)]
        self.op("Transmitter OFF (aircraft off). Survey of the band without it.")
        i.mark("AUTO A: transmitter off survey")
        off = parse_rssiscan(self._collect(i, scan, 60, "@end rssiscan"))
        self.op("Transmitter ON, as you would use it (aircraft as it is now). Do not move the sticks.")
        i.mark("AUTO A: transmitter on survey")
        on = parse_rssiscan(self._collect(i, scan, 60, "@end rssiscan"))
        cand = ranked_channels(off, on)
        self.result["steps"]["A_survey"] = {"label": "FREQUENCY DETECTION (energy, not packets)", "candidates": cand,
                                            "channels_scanned": len(on), "off": off, "on": on}
        return cand

    def step_b_timing(self, cands, preset="nrf1m", ms=1300, dbm=70):
        out = {}
        for c in cands:
            lines = self._collect(self.inst[0], ["preset " + preset, "ch %d" % c["channel"], "rssitrace %d %d" % (ms, dbm)],
                                  10, "@end rssitrace")
            out[c["channel"]] = burst_summary(parse_bursts(lines))
        unconfirmed = [ch for ch, v in out.items() if v.get("bursts", 0) < 3]
        self.result["steps"]["B_timing"] = {"label": "MEASURED (energy bursts)", "per_channel": out,
                                           "survey_only_not_confirmed": unconfirmed,
                                           "note": "survey rise without repeated bursts in the trace: not kept (e.g. Wi-Fi)"}
        return out

    def step_c_framing(self, cands, timing, secs=2.5, air_len=48):
        busiest = max(cands, key=lambda c: timing.get(c["channel"], {}).get("bursts", 0))["channel"]
        scores = family_scores(timing.get(busiest, {}))
        tried = []
        found = None
        for s in scores:
            if not s["testable"] or s["score"] == 0:
                tried.append({**s, "tested": False})
                continue
            fam = next(f for f in FAMILIES if f["name"] == s["family"])
            lines = self._collect(self.inst[0], ["preset " + fam["preset"], "sync " + fam["sync"],
                                                 "ch %d" % busiest, "rxraw %d" % air_len], secs)
            recs = [(n, r.t_us, r.ch, r.data) for n, r in enumerate(ca.parse("\n".join(lines))) if r.kind == "raw"]
            d = xd.discover(recs, min_frames=3)
            disc = [a for a in d["addresses"] if a["status"] == "discovered"]
            tried.append({**s, "tested": True, "channel": busiest, "captures": d["captures"],
                          "captures_with_crc_valid_frame": d["captures_with_valid_frame"],
                          "addresses": disc})
            if disc:
                found = {"family": fam, "addresses": disc, "channel": busiest}
                self.result.setdefault("metrics", {})["time_to_first_valid_packet_s"] = round(time.monotonic() - self._t0, 1)
                break
        amb = [t for t in tried if t.get("tested") and t.get("addresses")]
        self.result["steps"]["C_framing"] = {"label": "DECODING (sync matched and frame CRC valid)", "tried": tried,
                                            "ambiguous": len(amb) > 1}
        return found

    def step_e_membership(self, found, cands, secs=2.0):
        fam = found["family"]
        addrs = [a for a in found["addresses"]]
        main = max(addrs, key=lambda a: a["frames"])
        setup_of = lambda ch: ["xn 1 %d %d 0 %d" % (main["scrambled"], fam["rate"] == 250_000, main["enhanced"]),
                               "xaddr " + main["address"], "ch %d" % ch, "rx 32"]
        res = {}
        chans = [c["channel"] for c in cands]
        lock = threading.Lock()

        def work(inst, mine):
            for ch in mine:
                lines = self._collect(inst, setup_of(ch), secs)
                a = ca.analyse("\n".join(lines))
                with lock:
                    res[ch] = {"crc_valid": a["counts"]["crc_valid"], "crc_invalid": a["counts"]["crc_invalid"],
                               "lines": lines, "instrument": inst.id}
        n = len(self.inst)
        threads = [threading.Thread(target=work, args=(self.inst[k], chans[k::n])) for k in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        members = sorted(ch for ch, v in res.items() if v["crc_valid"] > 0)
        self.result["steps"]["E_membership"] = {
            "label": "DECODING per channel (recovered address)", "address": main["address"],
            "members": members, "per_channel": {ch: {k: v for k, v in r.items() if k != "lines"} for ch, r in res.items()},
            "instruments_used": n,
            "not_tested": "channels without a survey rise were not tested; absence there is not evidence"}
        return members, res

    def step_f_structure(self, members, res):
        per, values = {}, {}
        for ch in members:
            a = ca.analyse("\n".join(res[ch]["lines"]))
            per[ch] = {"slot_period_us": a["slots"]["slot_period_us"] if a.get("slots") else None,
                       "pattern": a["slots"]["observation_pattern"] if a.get("slots") else None,
                       "responses": a.get("responses")}
            recs = [r for r in ca.parse("\n".join(res[ch]["lines"])) if r.valid and len(r.data) == a["classes"]["primary_length"]]
            values[ch] = recs
        # chronological order from the slot phase of each channel on ONE instrument's continuous clock: the
        # transmitter's slot period is measured per channel; the cycle (slots per cycle x period) is common; each
        # channel's first observed packet gives its phase in the cycle. Valid only for channels measured by the
        # same instrument without a reset in between (else a clock map is needed).
        order = None
        T = [v["slot_period_us"] for v in per.values() if v["slot_period_us"]]
        pat = [v["pattern"] for v in per.values() if v["pattern"]]
        by_inst = defaultdict(list)
        for ch in members:
            by_inst[res[ch]["instrument"]].append(ch)
        if T and pat and len(members) >= 2:
            Tm = statistics.median(T)
            cyc = pat[0]["slots_per_cycle"] * Tm
            ph = {}
            for ch in members:
                if values[ch]:
                    t = [r.t_us for r in values[ch]]
                    # first packet of a dwell: the one after a long interval
                    starts = [b for a_, b in zip(t, t[1:]) if b - a_ > 1.5 * Tm] or t[:1]
                    ph[ch] = statistics.median(((x % cyc) / Tm) for x in starts[:50])
            same = len(by_inst) == 1
            seq = sorted(ph, key=lambda c: ph[c])
            order = {"order": seq, "phase_slots": {c: round(ph[c], 2) for c in seq}, "slot_us": round(Tm, 3),
                     "label": "INFERRED (slot phase on one instrument clock)" if same else
                              "UNRESOLVED: channels measured on different instruments need a clock map",
                     "valid": same}
        self.result["steps"]["F_structure"] = {"per_channel": per, "channel_order": order}
        return per, order

    def run(self):
        t0 = self._t0 = time.monotonic()
        cands = self.step_a_survey()
        if not cands:
            self.result["outcome"] = "no transmitter activity detected"
            return self.result
        timing = self.step_b_timing(cands)
        cands = [c for c in cands if timing.get(c["channel"], {}).get("bursts", 0) >= 3]
        self.result["steps"]["B_timing"]["candidates_confirmed"] = [c["channel"] for c in cands]
        found = self.step_c_framing(cands, timing)
        if not found:
            self.result["outcome"] = "frequencies detected, no frame decoded with the testable families"
            return self.result
        self.result["steps"]["D_address"] = {"label": "DISCOVERED from frame bits (CRC valid)",
                                            "addresses": found["addresses"], "family": found["family"]["name"]}
        members, res = self.step_e_membership(found, cands)
        self.step_f_structure(members, res)
        self.result["_member_lines"] = {ch: res[ch]["lines"] for ch in members}
        # a single active channel carrying one repeated payload is a beacon: bind candidate (INFERRED)
        if len(members) == 1:
            recs = [r for r in ca.parse("\n".join(res[members[0]]["lines"])) if r.valid]
            top = Counter(r.data.hex() for r in recs).most_common(1)
            if top and top[0][1] >= 0.9 * len(recs):
                self.result.update(bind_seen=True, bind_channel=members[0], bind_payloads=[top[0][0]])
        self.result["outcome"] = "decoded"
        self.result["elapsed_s"] = round(time.monotonic() - t0, 1)
        self.result.setdefault("metrics", {})["time_to_summary_s"] = self.result["elapsed_s"]
        return self.result
