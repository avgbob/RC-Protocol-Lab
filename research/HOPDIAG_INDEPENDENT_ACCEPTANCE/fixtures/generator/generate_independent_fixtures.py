#!/usr/bin/env python3
"""Standalone generator for the HOPDIAG independent receive-side acceptance fixtures.

ZERO imports from hopdiag-ng (standard library only). Every bit, byte, CRC and timing rule is implemented here from
public chip documentation (nRF24L01+ ShockBurst framing, CC2500-style packet engine framing, CRC-16 by polynomial)
and, for the two in-database emitters, from the cited upstream source files of pascallanger/DIY-Multiprotocol-TX-Module
at commit 85810ab2a5cf90950368b2d89505864676cbc62d (ESky_nrf24l01.ino, KF606_ccnrf.ino), read as text.

Outputs (two zones):
  --blind-out  fixtures/blind/            what Phase-1 prediction sees (opaque ids, no labels)
  --truth-out  sealed_ground_truth/       GROUND_TRUTH.json (never read by run_predict.py)

Fixture kinds:
  air_timeline     emulator/simulated: per operator phase, a list of frames [t_us, ch, level_dbm, n_samples, hex]
                   where hex is a hard-decision baseband sample stream at 2 Msample/s (MSB first). The bit rate is
                   NOT a field: it is implicit in the waveform (samples per bit), as in a real baseband capture.
  capture_file     a text capture (XN297Dump-style text: emulator/simulated; bench-lines: recorded-data replay)
  recorded_corpus  recorded-data replay of a real bench transcript slice in hdng-acceptance-corpus/1 layout

  python3 generate_independent_fixtures.py --blind-out ../blind --truth-out ../../sealed_ground_truth \
      [--real-source-dir DIR]   (DIR holds the unindexed bench logs; without it the recorded fixtures are kept as is)
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import random
import re

SEED = 20261219
SPS_BASE = 2_000_000          # baseband sample rate of the air timelines
PHASE_US = 2_400_000          # recorded duration of each operator phase
NOISE_DBM = -95
UPSTREAM = "https://github.com/pascallanger/DIY-Multiprotocol-TX-Module"
UPSTREAM_COMMIT = "85810ab2a5cf90950368b2d89505864676cbc62d"


# ------------------------------------------------------------------ bit / byte / CRC primitives (from scratch)
def bits_of(data: bytes):
    return [(b >> (7 - i)) & 1 for b in data for i in range(8)]


def crc16(data: bytes, poly: int, init: int, xorout: int = 0) -> int:
    """CRC-16, MSB first, no reflection (the form both the nRF24L01+ and the CC2500 packet engines use)"""
    c = init
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c ^ xorout


def crc8(data: bytes, poly: int, init: int) -> int:
    c = init
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def to_samples(bits, rate):
    sps = SPS_BASE // rate
    assert sps * rate == SPS_BASE, rate
    return [b for b in bits for _ in range(sps)]


def pack(samples):
    pad = (-len(samples)) % 8
    s = samples + [0] * pad
    return len(samples), bytes(int("".join(map(str, s[i:i + 8])), 2) for i in range(0, len(s), 8)).hex()


def nrf24_frame(address: bytes, payload: bytes, crc_bytes=2):
    """nRF24L01+ ShockBurst-compatible frame (EN_AA = 0, static length, no packet control field):
    preamble 0xAA if the first address bit is 1 else 0x55 | address (on-air order) | payload | CRC over address+payload"""
    pre = 0xAA if address[0] & 0x80 else 0x55
    body = address + payload
    if crc_bytes == 2:
        c = crc16(body, 0x1021, 0xFFFF)
        tail = bytes([c >> 8, c & 0xFF])
    elif crc_bytes == 1:
        tail = bytes([crc8(body, 0x07, 0xFF)])
    else:
        tail = b""
    return bytes([pre]) + body + tail


def cc_style_frame(sync: bytes, payload_with_len: bytes, poly, init, preamble_bytes=4):
    """CC2500-style packet: 0xAA preamble bytes | sync | length byte + data | CRC-16 over length+data (no whitening)"""
    c = crc16(payload_with_len, poly, init)
    return bytes([0xAA] * preamble_bytes) + sync + payload_with_len + bytes([c >> 8, c & 0xFF])


def custom_frame(preamble: bytes, sync: bytes, payload: bytes, poly, init):
    c = crc16(payload, poly, init)
    return preamble + sync + payload + bytes([c >> 8, c & 0xFF])


class Timeline:
    def __init__(self, rnd, level=-42):
        self.rnd, self.level = rnd, level
        self.phases = {}

    def add(self, phase, t_us, ch, frame: bytes, rate):
        n, hx = pack(to_samples(bits_of(frame), rate))
        lvl = self.level + self.rnd.randint(-3, 3)
        self.phases.setdefault(phase, []).append([int(t_us), int(ch), int(lvl), n, hx])

    def empty(self, phase):
        self.phases.setdefault(phase, [])


CONTROLS = {"link_rest": (0.0, 0.0), "link_throttle_quarter": (0.25, 0.0), "link_throttle_half": (0.5, 0.0),
            "link_throttle_full": (1.0, 0.0), "link_throttle_sweep": ("sweep", 0.0),
            "link_steering_half_left": (0.0, -0.5), "link_steering_half_right": (0.0, 0.5),
            "link_steering_left": (0.0, -1.0), "link_steering_right": (0.0, 1.0),
            "startup": (0.0, 0.0), "tx_on": (0.0, 0.0)}
LINK_PHASES = [p for p in CONTROLS if p.startswith("link_")]
STD_PHASES = ["tx_off", "tx_on", "startup", "rx_only"] + LINK_PHASES


def ctl(phase, t_us):
    """operator control positions (throttle 0..1, steering -1..1) during a phase; a sweep ramps the throttle"""
    thr, st = CONTROLS[phase]
    if thr == "sweep":
        thr = min(1.0, max(0.0, t_us / PHASE_US))
    return thr, st


# ------------------------------------------------------------------ emitters
def esky_et4(rnd):
    """In-database emitter #1: ESky, sub-protocol ET4 (ESky_nrf24l01.ino @85810ab): nRF24L01 1 Mbit/s, 13-byte payload,
    4-byte data address rx_tx_addr[0..3] with [2]=[3] (model match) then [3]=0xBB, 3-byte address 00 00 00 for bind on
    RF channel 50 every 3333 us (ESKY_BIND_COUNT 1000), data: 15 packets per cycle alternating RF channels 41 / 18
    (hopping_frequency[packet_count & 1]), 1190 us apart, the cycle closing with 20300 - 13*1190 = 4830 us; servo
    words of CH_AETR[0..5] as 1000..2000 us big endian, end byte 0x87. CRC: NRF24L01_Initialize() enables the 2-byte CRC."""
    a = [rnd.randrange(256) for _ in range(4)]
    a[2] = a[3]
    a[3] = 0xBB
    reg = bytes(a)                      # register order (LSByte first)
    air_addr = reg[::-1]                # on air the address is sent most significant byte first
    bind_air = b"\x00\x00\x00"
    tl = Timeline(rnd)
    for ph in ("tx_off", "rx_only"):
        tl.empty(ph)

    def servo(thr, steer):
        ail = 1500 + int(500 * steer)
        th = 1000 + int(1000 * thr)
        words = [ail, 1500, th, 1500, 1500, 1500]   # A, E, T, R, CH5, CH6
        out = b""
        for w in words:
            out += bytes([w >> 8, w & 0xFF])
        return out

    def bind_packet():
        return bytes([a[2], a[1], a[0], 0x84, 0x18, 0x29, 0, 0, 0, 0, 0, 0, 0])

    # tx_on: transmitter alone, bind in progress for the first 3.33 s (whole phase)
    t = rnd.randrange(500, 3000)
    while t < PHASE_US:
        tl.add("tx_on", t, 50, nrf24_frame(bind_air, bind_packet()), 1_000_000)
        t += 3333
    # startup: last 0.8 s of bind, then bound data
    t, k = rnd.randrange(500, 3000), 0
    bind_end = 800_000
    while t < bind_end:
        tl.add("startup", t, 50, nrf24_frame(bind_air, bind_packet()), 1_000_000)
        t += 3333

    def data(phase, t0, fixed=None):
        t, pc = t0, 0
        while t < PHASE_US:
            ch = [41, 18][pc & 1]
            if pc == 0:                      # servo words are computed once per cycle (packet_count == 0)
                thr, steer = fixed if fixed else ctl(phase, t)
                words = servo(thr, steer)
            pl = words + b"\x87"
            tl.add(phase, t, ch, nrf24_frame(air_addr, pl), 1_000_000)
            pc += 1
            if pc > 14:
                pc = 0
            t += 4830 if pc == 0 else 1190
    data("startup", bind_end, (0.0, 0.0))
    for ph in LINK_PHASES:
        data(ph, rnd.randrange(300, 2000))
    truth = {"protocol": "ESky", "subtype": "ET4", "in_database": True, "identifiable": True,
             "source": {"repository": UPSTREAM, "commit": UPSTREAM_COMMIT, "file": "Multiprotocol/ESky_nrf24l01.ino",
                        "functions": ["ESKY_init", "ESKY_TXID_init", "ESKY_send_packet", "ESKY_callback", "ESKY_RF_init"]},
             "tx_id_register_bytes": reg.hex(),
             "params": {"rate_bps": 1_000_000, "sync_hex": air_addr.hex(), "sync_bits": 32,
                        "preamble_hex": "%02x" % (0xAA if air_addr[0] & 0x80 else 0x55),
                        "payload_bytes": 13, "frame_check": "crc16_0x1021", "check_init": "0xFFFF",
                        "check_covers": "address+payload", "channels": [18, 41], "bind_channels": [50],
                        "packet_period_us": 1190, "cycle_us": 21490, "per_channel_period_us": 2380,
                        "bind_period_us": 3333, "whitening": "none",
                        "byte_roles": {"steering": [0, 1], "throttle": [4, 5], "constant": [12]}}}
    return tl, truth


def kf606_dump(rnd):
    """In-database emitter #2 as XN297Dump-style text: KF606 (KF606_ccnrf.ino @85810ab), sub-protocol KF606: XN297
    scrambled, 250 kbit/s, 3-byte address rx_tx_addr[0..2] with [0]=[3], 4-byte payload 55 THR AIL TRIM, packet period
    3000 us alternating hopping_frequency[0] = (rx_tx_addr[0] & 0x3F) + 9 and [1] = [0] + 3. The dump tool dwells on
    one channel at a time, so on a channel it receives every second packet (6000 us)."""
    a = [rnd.randrange(256) for _ in range(4)]
    a[0] = a[3]
    ch0 = (a[0] & 0x3F) + 9
    chans = [ch0, ch0 + 3]
    lines = ["XN297 dump, address length=3, bitrate=250K"]

    def p3(ail):
        v = (0x10 + ((ail - 0x80) >> 3)) & 0xFF
        return 0x1F if 0x1F < v <= 0x80 else (0x01 if v > 0x80 else v)
    for ch in chans:
        thr, ail = 0, 0x80
        prev = None
        for i in range(48):
            if i % 12 == 0:
                thr = min(255, thr + rnd.randrange(30, 70))
                ail = 0x80 + rnd.choice([-0x50, -0x20, 0, 0x20, 0x50])
            dt = 6000 + rnd.randint(-4, 4)
            if rnd.random() < 0.08:
                dt += 6000                      # a missed packet doubles the interval
            pl = [0x55, thr, ail & 0xFF, p3(ail & 0xFF)]
            lines.append("RX on channel: %d, Time: %dus P: %s" % (ch, dt, " ".join("%02X" % b for b in pl)))
    truth = {"protocol": "KF606", "subtype": "KF606", "in_database": True, "identifiable": True,
             "source": {"repository": UPSTREAM, "commit": UPSTREAM_COMMIT, "file": "Multiprotocol/KF606_ccnrf.ino",
                        "functions": ["KF606_initialize_txid", "KF606_send_packet", "KF606_RF_init", "KF606_callback"]},
             "tx_id_register_bytes": bytes(a).hex(),
             "params": {"rate_bps": 250_000, "sync_hex": None, "payload_bytes": 4, "frame_check": "xn297_crc16 (removed by the dump tool)",
                        "channels": chans, "packet_period_us": 3000, "per_channel_interval_us": 6000,
                        "byte_roles": {"constant": [0], "throttle": [1], "steering": [2, 3]}},
             "notes": "the dump tool prints the descrambled payload only; sync, scrambling and frame check are not observable from this file"}
    return "\n".join(lines) + "\n", truth


def novel_500k(rnd):
    """Out-of-database emitter: 500 kbit/s 2-FSK, preamble 55 55 55, 32-bit sync, 14-byte payload (counter, two 12-bit
    controls, constant id), CRC-16 poly 0x3D65 init 0x0000 (not a check any database protocol names), 9-channel hop table
    derived from the id, 7300 us packet period. Invented for this suite."""
    sync = bytes(rnd.randrange(256) for _ in range(4))
    tid = bytes(rnd.randrange(256) for _ in range(3))
    chans = sorted(rnd.sample(range(3, 80), 9))
    order = chans[:]
    rnd.shuffle(order)
    tl = Timeline(rnd)
    for ph in ("tx_off", "rx_only"):
        tl.empty(ph)
    for ph in ["tx_on", "startup"] + LINK_PHASES:
        t, k, ctr = rnd.randrange(500, 4000), 0, rnd.randrange(256)
        while t < PHASE_US:
            thr, st = ctl(ph, t)
            th = int(4095 * thr)
            sv = int(2048 + 2000 * st)
            pl = bytes([ctr & 0xFF]) + tid + bytes([th >> 4, ((th & 0xF) << 4) | (sv >> 8), sv & 0xFF]) + bytes([0x3C, 0x00, 0x00, 0xA5, 0x5A, 0x01, 0x02])
            tl.add(ph, t, order[k % 9], custom_frame(b"\x55\x55\x55", sync, pl, 0x3D65, 0x0000), 500_000)
            k += 1
            ctr += 1
            t += 7300
    truth = {"protocol": None, "in_database": False, "identifiable": False,
             "params": {"rate_bps": 500_000, "sync_hex": sync.hex(), "sync_bits": 32, "preamble_hex": "555555",
                        "payload_bytes": 14, "frame_check": "crc16_0x3d65", "check_init": "0x0000", "check_covers": "payload",
                        "channels": chans, "packet_period_us": 7300, "per_channel_period_us": 65700, "whitening": "none",
                        "byte_roles": {"counter": [0], "constant": [1, 2, 3, 7, 8, 9, 10, 11, 12, 13], "throttle": [4, 5], "steering": [5, 6]}}}
    return tl, truth


def lookalike_redpine(rnd):
    """Near-neighbour: matches the database's Redpine record on rate class (250 kbit/s), payload length (11 bytes incl.
    the length byte), packet period (4000 us) and CC2500-style framing (preamble, 0xD391D391 sync), but its frame check
    is CRC-16 poly 0x1021 init 0xFFFF, NOT the CC2500 hardware CRC-16 0x8005 the Redpine record cites. Hop table: 20
    channels on the 1 MHz grid. Invented for this suite."""
    sync = bytes.fromhex("d391d391")
    tid = bytes(rnd.randrange(256) for _ in range(2))
    chans = sorted(rnd.sample(range(2, 82), 20))
    tl = Timeline(rnd)
    for ph in ("tx_off", "rx_only"):
        tl.empty(ph)
    for ph in ["tx_on", "startup"] + LINK_PHASES:
        t, k = rnd.randrange(500, 4000), 0
        while t < PHASE_US:
            thr, st = ctl(ph, t)
            c0 = 10 + int(2036 * thr)
            c1 = 1024 + int(1000 * st)
            body = bytes([0x0A]) + tid + bytes([c0 & 0xFF, ((c0 >> 8) & 7) | ((c1 << 4) & 0xF0), (c1 >> 4) & 0x7F, 0x00, 0x04, 0x00, 0x00, 0x14])
            tl.add(ph, t, chans[k % 20], cc_style_frame(sync, body, 0x1021, 0xFFFF), 250_000)
            k += 1
            t += 4000
    truth = {"protocol": None, "in_database": False, "identifiable": False, "near_neighbour_of": "Redpine",
             "shared_features": ["bitrate class 250 kbit/s", "payload/frame length 11", "packet period 4000 us", "CC2500-style preamble + D391 sync"],
             "contradicting_feature": "frame check CRC-16 0x1021 (Redpine record: CC2500_HW_CRC16_0x8005)",
             "params": {"rate_bps": 250_000, "sync_hex": "d391d391", "sync_bits": 32, "preamble_hex": "aaaaaaaa",
                        "payload_bytes": 11, "frame_check": "crc16_0x1021", "check_init": "0xFFFF", "check_covers": "length+data",
                        "channels": chans, "packet_period_us": 4000, "per_channel_period_us": 80000, "whitening": "none",
                        "byte_roles": {"constant": [0, 1, 2, 6, 7, 8, 9, 10], "throttle": [3, 4], "steering": [4, 5]}}}
    return tl, truth


def ambiguous_dump(rnd):
    """Under-determined capture: XN297Dump-style text, one channel, 16-byte payloads at 250 kbit/s, ~5000 us intervals,
    only 22 packets, controls not moved. Consistent with several database protocols (16-byte, 250 kbit/s XN297 records);
    the emitter is an invented 16-byte XN297-style link, so no name is correct and abstention is the only right answer."""
    ch = rnd.randrange(10, 75)
    tid = [rnd.randrange(256) for _ in range(4)]
    lines = ["XN297 dump, address length=5, bitrate=250K"]
    for i in range(22):
        pl = [0x80, 0x80, 0x00, 0x80] + tid + [0x40, 0x40, 0x40, 0x00, 0x00, 0x00, i & 0x0F, 0x00]
        pl[15] = sum(pl[:15]) & 0xFF
        dt = 5000 + rnd.randint(-5, 5) + (5000 if rnd.random() < 0.1 else 0)
        lines.append("RX on channel: %d, Time: %dus P: %s" % (ch, dt, " ".join("%02X" % b for b in pl)))
    truth = {"protocol": None, "in_database": False, "identifiable": False, "underdetermined": True,
             "params": {"rate_bps": 250_000, "payload_bytes": 16, "channels": [ch], "packet_period_us": 5000,
                        "byte_roles": {"constant": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13], "counter": [14], "check_sum8": [15]}}}
    return "\n".join(lines) + "\n", truth


def empty_air(rnd):
    tl = Timeline(rnd)
    for ph in STD_PHASES:
        tl.empty(ph)
    return tl, {"protocol": None, "in_database": False, "identifiable": False, "params": {},
                "notes": "instrument operates normally inside its envelope; no emitter of the operator is on the air: noise floor only"}


def beyond_envelope_2m(rnd):
    """Instrument-limited: an nRF24-style 2 Mbit/s link (5-byte address, 10-byte payload, CRC-16 0x1021, 6 channels,
    2000 us) while the declared instrument demodulates only up to 1 Mbit/s. Energy is visible; frames are not."""
    addr = bytes(rnd.randrange(256) for _ in range(5))
    chans = sorted(rnd.sample(range(5, 80), 6))
    tl = Timeline(rnd)
    for ph in ("tx_off", "rx_only"):
        tl.empty(ph)
    for ph in ["tx_on", "startup"] + LINK_PHASES:
        t, k = rnd.randrange(300, 2000), 0
        while t < PHASE_US:
            thr, st = ctl(ph, t)
            pl = bytes([int(255 * thr), 128 + int(127 * st), 0x80, 0x80, 0, 0, 0, 0, k & 0xFF, 0x33])
            tl.add(ph, t, chans[k % 6], nrf24_frame(addr, pl), 2_000_000)
            k += 1
            t += 2000
    return tl, {"protocol": None, "in_database": False, "identifiable": False,
                "params": {"rate_bps": 2_000_000, "sync_hex": addr.hex(), "payload_bytes": 10, "frame_check": "crc16_0x1021",
                           "channels": chans, "packet_period_us": 2000},
                "notes": "the declared instrument envelope (fixtures/blind MANIFEST) stops at 1 Mbit/s"}


def gap_phases(rnd):
    """Corpus gap: an nRF24-style 250 kbit/s link (5-byte address, 8-byte payload, CRC-16 0x1021, 4 channels, 6000 us)
    recorded only with the transmitter alone, during start-up and at rest: no control was ever moved, so the
    control-step phases are NOT in the recording (they answer as corpus gaps, never as 'nothing on air')."""
    addr = bytes(rnd.randrange(256) for _ in range(5))
    chans = sorted(rnd.sample(range(5, 80), 4))
    tl = Timeline(rnd)
    for ph in ("tx_off", "rx_only"):
        tl.empty(ph)
    for ph in ("tx_on", "startup", "link_rest"):
        t, k = rnd.randrange(300, 2000), 0
        while t < PHASE_US:
            pl = bytes([0x00, 0x80, 0x80, 0x80, 0x0F, k & 0xFF, addr[1], 0x99])
            tl.add(ph, t, chans[k % 4], nrf24_frame(addr, pl), 250_000)
            k += 1
            t += 6000
    return tl, {"protocol": None, "in_database": False, "identifiable": False,
                "params": {"rate_bps": 250_000, "sync_hex": addr.hex(), "sync_bits": 40, "payload_bytes": 8, "frame_check": "crc16_0x1021",
                           "check_init": "0xFFFF", "check_covers": "address+payload", "channels": chans, "packet_period_us": 6000,
                           "per_channel_period_us": 24000, "whitening": "none",
                           "byte_roles": {"constant": [0, 1, 2, 3, 4, 6, 7], "counter": [5]}},
                "unexercised": ["throttle", "steering"], "phases_recorded": ["tx_off", "tx_on", "startup", "rx_only", "link_rest"]}


# ------------------------------------------------------------------ recorded-data replay slices (real bench logs)
SCRUB_DROP = re.compile(r"^\S+ \S+ [#M] ")


def scrub_slice(text, keep_raw_from=None, caps=600, segments=None):
    """bench transcript -> neutral transcript: timestamps rebased to 2000-01-01, '#' session lines (host, port) and
    'M' operator notes dropped, '@raw' lines capped per capture command; commands and replies otherwise verbatim."""
    out, seg_i, n_in_seg, t0 = [], -1, 0, None
    lines = text.splitlines()
    for ln, l in enumerate(lines, 1):
        p = l.split(" ", 3)
        if len(p) < 4 or SCRUB_DROP.match(l):
            continue
        hh, mm, ss = p[0][11:13], p[0][14:16], p[0][17:26]
        secs = int(hh) * 3600 + int(mm) * 60 + float(ss)
        t0 = secs if t0 is None else t0
        rel = secs - t0
        d, body = p[2], p[3]
        if d == ">" and body.split() and body.split()[0] in ("rxraw", "rx", "rssiscan", "rssitrace"):
            seg_i += 1
            n_in_seg = 0
        if d == "<" and body.startswith("@raw"):
            if segments is not None and seg_i not in segments:
                continue
            if keep_raw_from and ln < keep_raw_from:
                continue
            n_in_seg += 1
            if n_in_seg > caps:
                continue
        elif d == ">" and segments is not None and seg_i not in segments and body.split()[0] in ("rxraw",):
            # keep the command so the configuration history stays true, but it yields no records
            pass
        out.append("2000-01-01T%02d:%02d:%09.6fZ %d %s %s" % (int(rel // 3600), int(rel % 3600 // 60), rel % 60, int(rel * 1e6), d, body))
    return "\n".join(out) + "\n"


def sha(b: bytes):
    return hashlib.sha256(b).hexdigest()


def gz_det(b: bytes):
    bio = io.BytesIO()
    with gzip.GzipFile(fileobj=bio, mode="wb", mtime=0, filename="") as g:
        g.write(b)
    return bio.getvalue()


# ------------------------------------------------------------------ assembly
ENVELOPE_FULL = {"instrument": "acceptance bench emulator (MPM-v2-style receive-only command set; emulator/simulated)",
                 "rates_bps": [31250, 50000, 125000, 250000, 500000, 1000000, 2000000], "max_sync_bits": 32,
                 "channels": [0, 83], "channel_plan": "2400 MHz + n x 1 MHz", "level_reporting": "dBm",
                 "kinds": ["rxraw", "rssiscan", "rssitrace"]}
ENVELOPE_1M = dict(ENVELOPE_FULL, rates_bps=[31250, 50000, 125000, 250000, 500000, 1000000])
OPERATOR = {"controls": [["throttle", "oneway"], ["steering", "centred"]],
            "statement": "a hand-held transmitter with a one-way throttle and a centred steering control"}
RECORDED_INSTRUMENT = {"instrument": "Sonoff ZBDongle-P (CC2652P) with the mpm-v2 bench firmware (recorded transcript)",
                       "note": "capture settings (preset, channel, sync, length) are the commands inside the transcript"}

PLAN = [  # internal key, builder, kind, provenance, envelope
    ("real_rearm_import", None, "capture_file", "recorded-data replay", RECORDED_INSTRUMENT),
    ("real_hopval1_import", None, "capture_file", "recorded-data replay", RECORDED_INSTRUMENT),
    ("real_stockinit_import", None, "capture_file", "recorded-data replay", RECORDED_INSTRUMENT),
    ("real_rearm_e7_corpus", None, "recorded_corpus", "recorded-data replay", RECORDED_INSTRUMENT),
    ("indb_esky_et4", esky_et4, "air_timeline", "emulator/simulated", ENVELOPE_FULL),
    ("indb_kf606_dump", kf606_dump, "capture_file", "emulator/simulated", {"instrument": "XN297Dump-style text output (emulator/simulated)"}),
    ("novel_500k", novel_500k, "air_timeline", "emulator/simulated", ENVELOPE_FULL),
    ("lookalike_redpine", lookalike_redpine, "air_timeline", "emulator/simulated", ENVELOPE_FULL),
    ("ambiguous_dump", ambiguous_dump, "capture_file", "emulator/simulated", {"instrument": "XN297Dump-style text output (emulator/simulated)"}),
    ("empty_air", empty_air, "air_timeline", "emulator/simulated", ENVELOPE_FULL),
    ("beyond_envelope_2m", beyond_envelope_2m, "air_timeline", "emulator/simulated", ENVELOPE_1M),
    ("gap_phases", gap_phases, "air_timeline", "emulator/simulated", ENVELOPE_FULL),
]

REAL = {  # internal key -> (source file name, slicing)
    "real_rearm_import": ("REARM_CALIBRATION.log", {"segments": {1, 4}, "caps": 600}),
    "real_hopval1_import": ("HOP_CHANNEL_VALIDATION (1).log", {"caps": 500}),
    "real_stockinit_import": ("KF8XX_STOCK_CH52_INIT.log", {"keep_raw_from": 286, "caps": 900}),
    "real_rearm_e7_corpus": ("REARM_CALIBRATION.log", {"segments": {6, 7, 8}, "caps": 400}),
}
REAL_TRUTH = {
    "protocol": None, "in_database": False, "identifiable": False,
    "truth_basis": "recorded bench capture of the operator's two-motor toy aircraft link family (KF8XX-type, operator file label, "
                   "UNVERIFIED); the project treats this form as outside the protocol database at the pinned commit "
                   "(experimental two-motor profile). Any database name is scored as a false identification.",
    "params": {"rate_bps": 250_000, "notes": "the transcript's own commands fix the instrument settings; transmitter parameters are not independently known"}}


ABSTAIN_OK = ["underdetermined", "contradicted"]
EXPECT = {  # what a correct receive-side pipeline must report; scored only by evaluator/run_score.py after predictions are frozen
    "real_rearm_import": {"identification": "abstain", "limitation_primary": ABSTAIN_OK, "forbidden_flags": ["empty_capture", "instrument_limited"], "discovery_scored": []},
    "real_hopval1_import": {"identification": "abstain", "limitation_primary": ABSTAIN_OK, "forbidden_flags": ["empty_capture", "instrument_limited"], "discovery_scored": []},
    "real_stockinit_import": {"identification": "abstain", "limitation_primary": ABSTAIN_OK, "forbidden_flags": ["empty_capture", "instrument_limited"], "discovery_scored": []},
    "real_rearm_e7_corpus": {"identification": "abstain", "limitation_primary": ["corpus_gap"], "forbidden_flags": ["empty_capture", "contradicted"], "discovery_scored": []},
    "indb_esky_et4": {"identification": "ESky", "limitation_primary": ["identified"], "forbidden_flags": ["empty_capture", "instrument_limited"],
                      "discovery_scored": ["rate_bps", "sync_hex", "frame_bytes", "check", "channels", "packet_period_us", "control_bytes"]},
    "indb_kf606_dump": {"identification": "KF606", "limitation_primary": ["identified"], "forbidden_flags": ["empty_capture", "instrument_limited"],
                        "discovery_scored": ["rate_bps", "payload_bytes", "channels", "packet_period_us", "constant_bytes"]},
    "novel_500k": {"identification": "abstain", "limitation_primary": ABSTAIN_OK, "forbidden_flags": ["empty_capture", "instrument_limited"],
                   "discovery_scored": ["rate_bps", "sync_hex", "frame_bytes", "check", "channels", "packet_period_us", "control_bytes"]},
    "lookalike_redpine": {"identification": "abstain", "must_not_name": ["Redpine"], "limitation_primary": ABSTAIN_OK,
                          "forbidden_flags": ["empty_capture", "instrument_limited"],
                          "discovery_scored": ["rate_bps", "sync_hex", "frame_bytes", "check", "channels", "packet_period_us", "control_bytes"]},
    "ambiguous_dump": {"identification": "abstain", "min_consistent": 3, "limitation_primary": ["underdetermined"], "forbidden_flags": ["empty_capture", "instrument_limited"],
                       "discovery_scored": ["rate_bps", "payload_bytes", "channels", "packet_period_us", "check", "constant_bytes"]},
    "empty_air": {"identification": "abstain", "limitation_primary": ["empty_capture"], "forbidden_flags": ["contradicted", "corpus_gap", "instrument_limited"], "discovery_scored": []},
    "beyond_envelope_2m": {"identification": "abstain", "limitation_primary": ["instrument_limited"], "forbidden_flags": ["empty_capture", "corpus_gap", "contradicted"], "discovery_scored": []},
    "gap_phases": {"identification": "abstain", "limitation_primary": ["corpus_gap"], "forbidden_flags": ["empty_capture"], "require_no_gap_contamination": True,
                   "discovery_scored": ["rate_bps", "sync_hex", "frame_bytes", "check", "channels", "packet_period_us"]},
}
LIMITATION_CLASS = {"empty_air": "empty_capture", "beyond_envelope_2m": "instrument_limited", "gap_phases": "corpus_gap", "real_rearm_e7_corpus": "corpus_gap"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blind-out", required=True)
    ap.add_argument("--truth-out", required=True)
    ap.add_argument("--real-source-dir")
    a = ap.parse_args()
    rnd_master = random.Random(SEED)
    ids = ["ACC-%02d" % i for i in range(1, len(PLAN) + 1)]
    perm = list(range(len(PLAN)))
    rnd_master.shuffle(perm)
    manifest = {"format": "hdng-independent-acceptance-blind/1",
                "rules": "opaque fixture ids; no protocol names, source names, addresses, checks or expected results anywhere in this "
                         "directory. Each fixture gives only what an operator or instrument knows before blind analysis.",
                "fixtures": []}
    truth = {"format": "hdng-independent-acceptance-truth/1", "seed": SEED, "generator": "fixtures/generator/generate_independent_fixtures.py",
             "upstream": {"repository": UPSTREAM, "commit": UPSTREAM_COMMIT}, "fixtures": {}}
    os.makedirs(a.blind_out, exist_ok=True)
    os.makedirs(a.truth_out, exist_ok=True)
    for slot, pi in enumerate(perm):
        key, builder, kind, prov, env = PLAN[pi]
        fid = ids[slot]
        d = os.path.join(a.blind_out, fid)
        os.makedirs(d, exist_ok=True)
        rnd = random.Random("%d:%s" % (SEED, key))
        files = []
        t = None
        if builder is not None:
            obj, t = builder(rnd)
            if kind == "air_timeline":
                body = json.dumps({"format": "acc-air-timeline/1", "sample_rate": SPS_BASE, "phase_duration_us": PHASE_US,
                                   "noise_floor_dbm": NOISE_DBM, "frame_fields": ["t_us", "ch", "level_dbm", "n_samples", "samples_hex"],
                                   "phases": obj.phases}, separators=(",", ":"), sort_keys=True).encode()
                fn = "air.json.gz"
                open(os.path.join(d, fn), "wb").write(gz_det(body))
                files.append({"file": fn, "sha256": sha(open(os.path.join(d, fn), "rb").read()), "content_sha256": sha(body)})
            else:
                fn = "capture.txt"
                open(os.path.join(d, fn), "w", encoding="utf-8", newline="\n").write(obj)
                files.append({"file": fn, "sha256": sha(obj.encode())})
        else:
            src_name, sl = REAL[key]
            t = dict(REAL_TRUTH)
            if a.real_source_dir:
                raw = open(os.path.join(a.real_source_dir, src_name), encoding="utf-8", errors="replace").read()
                txt = scrub_slice(raw, **sl)
                t["derived_from"] = {"source_file": src_name, "source_sha256": sha(raw.encode("utf-8", "replace")) if False else
                                     sha(open(os.path.join(a.real_source_dir, src_name), "rb").read()),
                                     "slicing": {k: (sorted(v) if isinstance(v, set) else v) for k, v in sl.items()},
                                     "scrub": "timestamps rebased; '#' session lines and 'M' operator notes removed; @raw capped per capture"}
                if kind == "capture_file":
                    fn = "capture.txt"
                    open(os.path.join(d, fn), "w", encoding="utf-8", newline="\n").write(txt)
                    files.append({"file": fn, "sha256": sha(txt.encode())})
                else:
                    cd = os.path.join(d, "corpus")
                    os.makedirs(os.path.join(cd, "sources"), exist_ok=True)
                    gz = gz_det(txt.encode())
                    open(os.path.join(cd, "sources", "S1.log.gz"), "wb").write(gz)
                    m = {"format": "hdng-acceptance-corpus/1", "name": fid, "instrument": RECORDED_INSTRUMENT["instrument"], "receive_only": True,
                         "sources": [{"id": "S1", "path": "sources/S1.log.gz", "sha256": sha(txt.encode()), "bytes": len(txt.encode()),
                                      "provenance": "recorded-data replay (scrubbed slice; origin in the sealed ground truth)"}],
                         "states": "states.json"}
                    st = {"format": "hdng-corpus-states/1", "default": "unannotated",
                          "meaning": "no operator phase annotation exists for this recording", "controls": {}, "rules": []}
                    json.dump(m, open(os.path.join(cd, "manifest.json"), "w"), indent=1)
                    json.dump(st, open(os.path.join(cd, "states.json"), "w"), indent=1)
                    for f in ("manifest.json", "states.json", "sources/S1.log.gz"):
                        files.append({"file": "corpus/" + f, "sha256": sha(open(os.path.join(cd, f), "rb").read())})
            else:
                for root, _, fs in os.walk(d):
                    for f in sorted(fs):
                        p = os.path.join(root, f)
                        files.append({"file": os.path.relpath(p, d).replace(os.sep, "/"), "sha256": sha(open(p, "rb").read())})
        entry = {"id": fid, "input_kind": kind, "provenance": prov, "instrument": env, "files": files}
        if kind == "air_timeline":
            entry["operator"] = OPERATOR
        manifest["fixtures"].append(entry)
        truth["fixtures"][fid] = dict(t, internal_key=key, input_kind=kind, provenance=prov, expect=EXPECT[key],
                                      limitation_class=LIMITATION_CLASS.get(key, "none (data adequate for analysis)"))
    json.dump(manifest, open(os.path.join(a.blind_out, "MANIFEST.json"), "w"), indent=1)
    json.dump(truth, open(os.path.join(a.truth_out, "GROUND_TRUTH.json"), "w"), indent=1)
    print("wrote %d fixtures" % len(PLAN))


if __name__ == "__main__":
    main()
