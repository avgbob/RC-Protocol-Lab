#!/usr/bin/env python3
"""Hardware-vs-simulator empirical comparison for HOPDIAG-NG (stdlib only).

measure(root) reads the recorded hardware corpora in an RC-Protocol-Lab checkout (read-only) and runs the
pure-Python IRX4 simulator (host/irx4/pysim.py) of the same checkout, and returns one dict of metrics.
Every hardware metric names its source file relative to the repository root.

Usage:  python3 measure_corpora.py <RC-Protocol-Lab checkout>     (prints JSON)
"""
from __future__ import annotations

import gzip
import json
import os
import re
import statistics
import sys
from collections import Counter

R_PRE = re.compile(r"^(\d{4}-\d{2}-\d{2}T[0-9:.]+Z?)\s+(\d+)\s+([<>M#])\s?(.*)$")
R_PRE341 = re.compile(r"^(?:# )?(\d{4}-\d{2}-\d{2}T[0-9:.+]+)\s+(.*)$")
R_REC = re.compile(r"^([A-Z]),(\d+),(.*)\*([0-9A-Fa-f]{2})$")
R_RAW = re.compile(r"^@raw (\d+) (\d+) ([0-9a-fA-F]+)((?: [a-z_]+=-?\w*)*)$")
R_RX = re.compile(r"^@rx (\d+) (\d+) ([0-9a-fA-F]*) crc=(ok|bad) rssi=(-?\d+) foff=(-?\d+)$")
R_RSSI = re.compile(r"^@rssi (\d+) (\d+) busy=(\d+)/(\d+) max=(-?\d+)")
R_MIN = re.compile(r"@ok rxraw len=\d+ min=(-?\d+)")


def _open(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return open(path, encoding="utf-8", errors="replace")


def _q(v, p):
    v = sorted(v)
    return v[int(round(p * (len(v) - 1)))] if v else None


def _r(x, n=4):
    return None if x is None else round(x, n)


def _utc_s(u):
    # seconds of day from an ISO timestamp (enough for deltas inside one log)
    t = u.split("T")[1].rstrip("Z").split("+")[0]
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def interval_stats(ts):
    """inter-arrival statistics of a device-clock timestamp series (us)"""
    d = [b - a for a, b in zip(ts, ts[1:])]
    pos = [x for x in d if x > 0]
    out = {"n": len(ts), "negative_steps": sum(1 for x in d if x < 0), "zero_steps": sum(1 for x in d if x == 0)}
    if len(pos) < 3:
        return out
    med = statistics.median(pos)
    miss = [1 if x > 1.5 * med else 0 for x in pos]
    mu = sum(miss) / len(miss)
    ac1 = None
    if 0 < mu < 1:
        cov = sum((miss[i] - mu) * (miss[i + 1] - mu) for i in range(len(miss) - 1)) / (len(miss) - 1)
        ac1 = cov / (mu * (1 - mu))
    near = [x for x in pos if 0.5 * med <= x <= 1.5 * med]
    out.update(median_us=med, p99_us=_q(pos, 0.99), max_us=max(pos), long_gap_fraction=_r(mu),
               long_gap_lag1_autocorr=_r(ac1, 3), jitter_sd_us=_r(statistics.pstdev(near), 1) if len(near) > 2 else None)
    return out


# ---------------------------------------------------------------- Sonoff / mpm-v2 bench transcripts (hardware)
def sonoff_transcript(path):
    lines = list(_open(path))
    recv_utc, mono, cmd_lat, pending = [], [], [], None
    raw_n = raw_sub = raw_noise = raw_bad = rx_n = rx_bad = malformed = 0
    rssis_raw, cur_min = [], None
    for l in lines:
        s = l.rstrip("\r\n")
        m = R_PRE.match(s)
        if not m:
            continue
        utc, mo, d, body = m.group(1), int(m.group(2)), m.group(3), m.group(4).strip()
        if d == ">":
            pending = (_utc_s(utc), body)
            continue
        if d != "<":
            continue
        recv_utc.append(utc)
        mono.append(mo)
        if pending and (body.startswith("@ok") or body.startswith("@err")):
            cmd_lat.append((_utc_s(utc) - pending[0]) * 1000.0)
            pending = None
        mm = R_MIN.search(body)
        if mm:
            cur_min = int(mm.group(1))
        elif body.startswith("@ok rxraw"):
            cur_min = None
        if body.startswith("@raw"):
            r = R_RAW.match(body)
            if not r:
                raw_bad += 1
                continue
            raw_n += 1
            kv = dict(x.split("=", 1) for x in r.group(4).split() if "=" in x)
            try:
                rs = int(kv.get("rssi", ""))
            except ValueError:
                raw_bad += 1
                continue
            rssis_raw.append(rs)
            if cur_min is not None and rs < cur_min:
                raw_sub += 1
            if rs <= -90:
                raw_noise += 1
        elif body.startswith("@rx"):
            r = R_RX.match(body)
            if not r:
                malformed += 1
                continue
            rx_n += 1
            rx_bad += r.group(4) == "bad"
        elif body.startswith("@") and not body.startswith(("@ok", "@err", "@rssi", "@end", "@burst", "@timing")):
            malformed += 1
    same = sum(1 for a, b in zip(recv_utc, recv_utc[1:]) if a == b)
    runs, run = [], 1
    for a, b in zip(recv_utc, recv_utc[1:]):
        if a == b:
            run += 1
        else:
            runs.append(run)
            run = 1
    runs.append(run)
    dm = sorted({b - a for a, b in zip(mono, mono[1:]) if b > a})
    ms_quant = sum(1 for x in mono if x % 1_000_000 == 0) / len(mono) if mono else None
    tick = [x / 1e6 for x in dm if x / 1e6 < 200]
    near_15_6 = sum(1 for x in tick if min(x % 15.625, 15.625 - x % 15.625) <= 1.0) / len(tick) if tick else None
    return {"lines": len(lines), "received_lines": len(recv_utc),
            "host_lines_sharing_previous_timestamp": _r(same / max(1, len(recv_utc) - 1)),
            "host_max_lines_per_timestamp": max(runs) if runs else 0,
            "host_monotonic_whole_ms_fraction": _r(ms_quant), "host_monotonic_deltas_on_15_625ms_grid": _r(near_15_6),
            "command_reply_ms_median": _r(statistics.median(cmd_lat), 1) if cmd_lat else None,
            "command_reply_ms_p95": _r(_q(cmd_lat, 0.95), 1) if cmd_lat else None, "commands_timed": len(cmd_lat),
            "raw_frames": raw_n, "raw_frames_below_configured_min": raw_sub,
            "raw_below_min_fraction": _r(raw_sub / raw_n) if raw_n else None,
            "raw_frames_rssi_le_-90": raw_noise, "raw_noise_fraction": _r(raw_noise / raw_n) if raw_n else None,
            "raw_lines_unparseable": raw_bad, "rx_frames": rx_n, "rx_crc_bad": rx_bad, "other_malformed_event_lines": malformed,
            "raw_rssi_sd_db": _r(statistics.pstdev(rssis_raw), 2) if len(rssis_raw) > 2 else None}


def sonoff_framed(path):
    """bare @rx capture (no transcript prefix): crc, malformed, rssi / foff spread, control-packet intervals"""
    ok = bad = mal = 0
    rs_strong, foff_strong, t_ctl = [], [], []
    for l in _open(path):
        s = l.strip()
        if not s.startswith("@rx"):
            continue
        m = R_RX.match(s)
        if not m:
            mal += 1
            continue
        if m.group(4) == "bad":
            bad += 1
        else:
            ok += 1
        if len(m.group(3)) >= 18:            # 9-byte control packets (transmitter)
            rs_strong.append(int(m.group(5)))
            foff_strong.append(int(m.group(6)))
            t_ctl.append(int(m.group(1)))
    return {"rx_ok": ok, "rx_crc_bad": bad, "malformed": mal, "malformed_fraction": _r(mal / max(1, ok + bad + mal), 5),
            "control_packets": len(rs_strong), "control_rssi_sd_db": _r(statistics.pstdev(rs_strong), 2),
            "control_rssi_range": [min(rs_strong), max(rs_strong)], "control_foff_sd": _r(statistics.pstdev(foff_strong), 2),
            "control_intervals": interval_stats(t_ctl)}


def rssiscan_stats(lines):
    busy, mx = [], []
    for s in lines:
        m = R_RSSI.match(s)
        if m:
            b, n = int(m.group(3)), int(m.group(4))
            busy.append(b / n if n else 0.0)
            mx.append(int(m.group(5)))
    if not busy:
        return {"channels": 0}
    return {"channels": len(busy), "busy_mean": _r(statistics.mean(busy)), "busy_max": _r(max(busy)),
            "channels_busy_ge_5pct": sum(1 for b in busy if b >= 0.05),
            "max_dbm_median": statistics.median(mx), "max_dbm_max": max(mx),
            "channels_max_ge_-70dbm": sum(1 for x in mx if x >= -70), "channels_max_le_-95dbm": sum(1 for x in mx if x <= -95)}


def first_baseline_scan(path, marker="[tx_off]"):
    """the first complete rssiscan after the operator's 'everything off' marker"""
    seen, out = False, []
    for l in _open(path):
        m = R_PRE.match(l.rstrip("\r\n"))
        if not m:
            continue
        body = m.group(4).strip()
        if m.group(3) == "M" and marker in body:
            seen = True
            continue
        if seen and m.group(3) == "<":
            if body.startswith("@rssi"):
                out.append(body)
            elif body.startswith("@end rssiscan") and out:
                break
    return out


# ---------------------------------------------------------------- HOPDIAG 3.4.1 USB log (hardware) vs 3.x simulation logs
def hopdiag_records(path):
    lines = list(_open(path))
    rec = ck_bad = unparse = cmd = 0
    seqs, ts, wdev = [], [], []
    for l in lines:
        s = l.rstrip("\r\n")
        m = R_PRE341.match(s)
        if m:
            ts.append(m.group(1))
            s = m.group(2)
        if s.startswith(">") or not s.strip():
            cmd += 1
            continue
        r = R_REC.match(s)
        if not r:
            unparse += 1
            continue
        body = s[:s.rindex("*")]
        x = 0
        for ch in body:
            x ^= ord(ch)
        if x != int(r.group(4), 16):
            ck_bad += 1
            continue
        rec += 1
        seqs.append(int(r.group(2)))
        if r.group(1) == "W":
            f = s.split(",")
            try:
                wdev.append(int(f[10]))
            except (IndexError, ValueError):
                pass
    steps = [b - a for a, b in zip(seqs, seqs[1:])]
    missing = sum(x - 1 for x in steps if x > 1)
    gaps = [x - 1 for x in steps if x > 1]
    same = sum(1 for a, b in zip(ts, ts[1:]) if a == b)
    runs, run = [], 1
    for a, b in zip(ts, ts[1:]):
        if a == b:
            run += 1
        else:
            runs.append(run)
            run = 1
    if ts:
        runs.append(run)
    wd = [b - a for a, b in zip(wdev, wdev[1:])]
    wpos = [x for x in wd if x > 0]
    wmed = statistics.median(wpos) if wpos else None
    return {"lines": len(lines), "records_ok": rec, "checksum_failures": ck_bad, "unparseable_lines": unparse,
            "command_or_blank_lines": cmd, "seq_missing_records": missing, "seq_gap_events": len(gaps),
            "seq_max_gap": max(gaps) if gaps else 0, "seq_backward_steps": sum(1 for x in steps if x <= 0),
            "loss_fraction": _r(missing / max(1, missing + rec), 5),
            "host_lines_sharing_previous_timestamp": _r(same / max(1, len(ts) - 1)) if ts else None,
            "host_max_lines_per_timestamp": max(runs) if runs else None,
            "W_device_interval_median_us": wmed,
            "W_device_discontinuities_gt_2x": sum(1 for x in wpos if wmed and x > 2 * wmed) + sum(1 for x in wd if x <= 0)}


# ---------------------------------------------------------------- XN297Dump recordings (hardware, community)
def xn297dump_lines(path):
    n = pk = trunc = 0
    for l in _open(path):
        s = l.rstrip("\r\n")
        if not s.strip():
            continue
        n += 1
        if re.match(r"^(RX|P\(|ch|Channel|Proto|Protocol|XN297|Trying|Detecting|-{3,}|Address|Payload|Packet|Bitrate|Mode)", s, re.I):
            continue
        if re.search(r"[0-9A-Fa-f]{2}( [0-9A-Fa-f]{2}){3,}", s):
            pk += 1
            if not re.search(r"[0-9A-Fa-f]{2}$", s.strip()):
                trunc += 1
    return {"lines": n, "packet_like_lines": pk, "packet_lines_not_ending_in_hex": trunc}


# ---------------------------------------------------------------- simulator runs (emulator/simulated)
def run_pysim(root):
    h = os.path.join(root, "hopdiag-ng")
    for p in (os.path.join(h, "host", "irx4"), os.path.join(h, "sim")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import demo_worlds as dw  # noqa: PLC0415
    import instrument as IN  # noqa: PLC0415
    import link as L  # noqa: PLC0415
    import pysim  # noqa: PLC0415
    w = dw.DemoWorld()
    inst = IN.Irx4Instrument(L.Link(pysim.PySim(w)))
    inst.phase = "tx_off"
    base = inst.acquire({"kind": "rssiscan", "rate": 1_000_000, "first": 0, "last": 83, "ms": 150, "min_dbm": -70})
    inst.phase = "link_rest"
    ch = w.hops[0]
    cap = inst.acquire({"kind": "rxraw", "rate": w.rate, "ch": ch, "sync": w.sync.hex(), "len": 16, "seconds": 6,
                        "min_dbm": -75})
    wrong = inst.acquire({"kind": "rxraw", "rate": w.rate, "ch": ch, "sync": "e7e7e7e7", "len": 16, "seconds": 6,
                          "min_dbm": -75})
    inst.phase = "tx_off"
    cs = inst.acquire({"kind": "rxraw", "rate": w.rate, "ch": ch, "sync": "aa", "len": 16, "seconds": 6, "min_dbm": -95})
    ts, rs = [], []
    for s in cap["lines"]:
        m = R_RAW.match(s)
        if m:
            ts.append(int(m.group(1)))
            kv = dict(x.split("=", 1) for x in m.group(4).split() if "=" in x)
            if "rssi" in kv:
                rs.append(int(kv["rssi"]))
    hop_n = len(w.hops)
    return {"model": "host/irx4/pysim.py via link.Link + instrument.Irx4Instrument, DemoWorld()",
            "baseline_rssiscan_tx_off": rssiscan_stats(base["lines"]),
            "matched_capture": {"frames": len(ts), "expected_frames_if_lossless": int(6e6 / (w.period * hop_n)),
                                "rssi_sd_db": _r(statistics.pstdev(rs), 2) if len(rs) > 2 else None,
                                "unparseable": sum(1 for s in cap["lines"] if s.startswith("@raw") and not R_RAW.match(s)),
                                "intervals": interval_stats(ts)},
            "wrong_sync_capture_frames": len([s for s in wrong["lines"] if s.startswith("@raw")]),
            "carrier_sense_tx_off_bursts": cs.get("bursts", len(cs["lines"])),
            "host_timestamps": "virtual device clock ('#tick'); no host receive time, no chunking"}


SOURCES = {
    "sonoff_flight_ch27": "hopdiag-ng/tests/fixtures/sonoff_f35_stock_flight_ch27_20261218/capture_sanitized.txt",
    "sonoff_auto_scan_01": "hopdiag-ng/tests/acceptance_corpus/20261218/sources/AUTO_SCAN_01.log.gz",
    "sonoff_hop_channel_validation": "hopdiag-ng/tests/acceptance_corpus/20261218/sources/HOP_CHANNEL_VALIDATION.log.gz",
    "sonoff_passive_live": "hopdiag-ng/results/live_blind1_20261218/frozen_PASSIVE_LIVE_20261218_152948/transcript_dongle0.log",
    "sonoff_live_blind1": "hopdiag-ng/tests/acceptance_corpus/20261218_live_blind1/sources/LIVE_BLIND1_transcript.log.gz",
    "sonoff_rx_id_both_aircraft": "hopdiag-ng/tests/acceptance_corpus/20261218_rx_identity/sources/RX_ID_ISOLATION_150504_04_BOTH_AIRCRAFT.log.gz",
    "hopdiag341_usb_hw": "research/F35_V11_V13_CONFIRMATION_RUN_20261217/raw/hdagent_lab/raw_20261217_230707.log",
    "hopdiag3x_sim_M_iso": "hopdiag/sim_logs_3.1_to_3.4.1/M_iso.log",
    "hopdiag3x_sim_M_cont": "hopdiag/sim_logs_3.1_to_3.4.1/M_cont.log",
    "hopdiag3x_sim_X_10_0": "hopdiag/sim_logs_3.1_to_3.4.1/X_10_0.log",
    "hopdiag3x_sim_X_11_0": "hopdiag/sim_logs_3.1_to_3.4.1/X_11_0.log",
    "xn297dump_J20": "hopdiag-ng/tests/fixtures/historical_xn297dump/801_10367910_J20.log",
    "xn297dump_su35": "hopdiag-ng/tests/fixtures/historical_xn297dump/1103_19653584_su35_planeoff.txt",
    "xn297dump_auto": "hopdiag-ng/tests/fixtures/historical_xn297dump/542_hexwell_GiornoMessed_AUTO_dump.txt",
}


def measure(root, with_sim=True):
    p = lambda k: os.path.join(root, SOURCES[k])  # noqa: E731
    out = {"hardware-validated": {}, "emulator/simulated": {}, "sources": SOURCES}
    hw = out["hardware-validated"]
    hw["sonoff_flight_ch27_framed"] = sonoff_framed(p("sonoff_flight_ch27"))
    for k in ("sonoff_auto_scan_01", "sonoff_hop_channel_validation", "sonoff_passive_live", "sonoff_live_blind1",
              "sonoff_rx_id_both_aircraft"):
        hw[k] = sonoff_transcript(p(k))
    hw["sonoff_passive_live_baseline_rssiscan_tx_off"] = rssiscan_stats(first_baseline_scan(p("sonoff_passive_live")))
    hw["hopdiag341_usb"] = hopdiag_records(p("hopdiag341_usb_hw"))
    for k in ("xn297dump_J20", "xn297dump_su35", "xn297dump_auto"):
        hw[k] = xn297dump_lines(p(k))
    sim = out["emulator/simulated"]
    for k in ("hopdiag3x_sim_M_iso", "hopdiag3x_sim_M_cont", "hopdiag3x_sim_X_10_0", "hopdiag3x_sim_X_11_0"):
        sim[k] = hopdiag_records(p(k))
    if with_sim:
        sim["irx4_pysim"] = run_pysim(root)
    return out


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1]), indent=1, sort_keys=True))
