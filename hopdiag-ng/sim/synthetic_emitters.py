"""Held-out synthetic observation sets for the emitter / channel-role analysis (host/passive/emitters.py).

Each scenario draws its parameters at random (seeded); the ranges deliberately EXCLUDE the values of the real corpus
(packet intervals near 5.0 / 5.36 / 6.4 ms, the 102.4 ms interference period, the 109.7 ms superframe), so the
classifier cannot pass by having learned them. One instrument captures one channel at a time (sequential captures on
one continuous instrument clock); the emitter clock runs at a random ppm offset from it.

  gated_copy      one emitter, weaker copies on other channels received only inside windows of an EXTERNAL
                  periodic process (period drawn 30..300 ms, excluding +-5 % of 102.4 ms)
  ungated_copy    weaker copies (18..40 dB down) with random losses, no gating
  hopping         round-robin or repeating pseudo-random sequence over 3..6 channels, levels within +-3 dB
  intermittent    one emitter transmitting k slots then silent, superframe 40..400 ms (excluding 105..115 ms)
  overlap_two     two independent devices on one channel (different intervals, levels, identities)
  overlap_one     one device sending two frame types on alternating slots of one clock
  hop_plus_copies hopping set plus gated weak copies on neighbours
Truth is returned alongside each observation set."""
from __future__ import annotations

import random


def _excl(rnd, lo, hi, bad):
    while True:
        v = rnd.uniform(lo, hi)
        if all(not (a <= v <= b) for a, b in bad):
            return v


BAD_T = [(4900, 5100), (5300, 5420), (6300, 6500)]


def _emit(t0, T, dur_us, ppm, loss, rnd):
    out, t = [], t0
    k = 0
    while t < t0 + dur_us:
        if rnd.random() >= loss:
            out.append(t + rnd.gauss(0, 3))
        k += 1
        t = t0 + k * T * (1 + ppm * 1e-6)
    return out


def _obs(ch, times, key, rssi, rnd, verr_p=0.0):
    return {"channel": ch, "raw": len(times), "duration_s": None,
            "frames": [{"t": int(t), "rssi": int(round(rssi + rnd.gauss(0, 1))), "key": key,
                        "verr": (rnd.randint(1, 6) if rnd.random() < verr_p else 0)} for t in sorted(times)]}


def gated_copy(rnd):
    T = _excl(rnd, 2000, 15000, BAD_T)
    G = _excl(rnd, 30000, 300000, [(97000, 108000)])
    open_us = rnd.uniform(0.6, 3.0) * T
    ppm = rnd.uniform(-800, 800)
    chs = rnd.sample(range(5, 80), 4)
    prim, copies = chs[0], chs[1:]
    obs, t = [], 1_000_000
    D = rnd.uniform(8, 20) * 1e6
    obs.append(_obs(prim, _emit(t, T, D, ppm, 0.05, rnd), "A", -30, rnd))
    truth = {prim: "primary"}
    gphase = rnd.uniform(0, G)
    for c in copies:
        t += D + 2e6
        fr = [x for x in _emit(t, T, D, ppm, 0.1, rnd) if ((x - gphase) % G) < open_us]
        obs.append(_obs(c, fr, "A", -30 - rnd.uniform(20, 45), rnd, 0.3))
        truth[c] = "off_channel_copy"
    return obs, {"roles": truth, "devices": 1, "gating_period_us": G}


def ungated_copy(rnd):
    T = _excl(rnd, 2000, 15000, BAD_T)
    ppm = rnd.uniform(-800, 800)
    chs = rnd.sample(range(5, 80), 3)
    obs, t = [], 1_000_000
    D = rnd.uniform(8, 20) * 1e6
    obs.append(_obs(chs[0], _emit(t, T, D, ppm, 0.05, rnd), "A", -28, rnd))
    truth = {chs[0]: "primary"}
    for c in chs[1:]:
        t += D + 2e6
        obs.append(_obs(c, _emit(t, T, D, ppm, rnd.uniform(0.2, 0.7), rnd), "A", -28 - rnd.uniform(18, 40), rnd, 0.3))
        truth[c] = "off_channel_copy"
    return obs, {"roles": truth, "devices": 1}


def hopping(rnd):
    N = rnd.randint(3, 6)
    T = _excl(rnd, 1500, 12000, BAD_T)
    ppm = rnd.uniform(-800, 800)
    chs = rnd.sample(range(5, 80), N)
    pseudo = rnd.random() < 0.5
    if pseudo:                                     # repeating pseudo-random sequence of length 2N
        seq = [rnd.choice(chs) for _ in range(2 * N)]
        for c in chs:
            if c not in seq:
                seq[rnd.randrange(len(seq))] = c
    else:
        seq = list(chs)
    L = len(seq)
    D = rnd.uniform(8, 20) * 1e6
    obs, t = [], 1_000_000
    truth = {}
    for c in chs:
        if c not in seq:
            continue
        slots = [i for i, x in enumerate(seq) if x == c]
        fr = []
        k = int(t // (T * (1 + ppm * 1e-6))) + 1
        while True:
            ts = k * T * (1 + ppm * 1e-6)
            if ts > t + D:
                break
            if (k % L) in slots and rnd.random() > 0.08:
                fr.append(ts + rnd.gauss(0, 3))
            k += 1
        obs.append(_obs(c, fr, "H", -35 + rnd.uniform(-3, 3), rnd))
        truth[c] = "hop_channel"
        t += D + 2e6
    return obs, {"roles": truth, "devices": 1, "pseudo": pseudo}


def intermittent(rnd):
    T = _excl(rnd, 2000, 12000, BAD_T)
    P = _excl(rnd, 40000, 400000, [(105000, 115000)])
    k_active = max(2, int(rnd.uniform(0.3, 0.8) * P / T))
    ppm = rnd.uniform(-800, 800)
    ch = rnd.randrange(5, 80)
    D = rnd.uniform(10, 25) * 1e6
    fr = []
    n = 0
    t0 = 1_000_000
    while True:
        ts = t0 + n * T * (1 + ppm * 1e-6)
        if ts > t0 + D:
            break
        sf = int((n * T) // P)
        pos = n * T - sf * P
        if pos < k_active * T and rnd.random() > 0.05:
            fr.append(ts + rnd.gauss(0, 3))
        n += 1
    silent = P - k_active * T
    return [_obs(ch, fr, "W", -33, rnd)], {"roles": {ch: "primary"}, "devices": 1, "window_period_us": P * (1 + ppm * 1e-6),
                                           "silent_us": silent}


def overlap_two(rnd):
    T1 = _excl(rnd, 2000, 12000, BAD_T)
    while True:
        T2 = _excl(rnd, 2000, 12000, BAD_T)
        if abs(T2 / T1 - 1) > 0.03:
            break
    ch = rnd.randrange(5, 80)
    D = rnd.uniform(10, 20) * 1e6
    a = _emit(1_000_000, T1, D, rnd.uniform(-800, 800), 0.05, rnd)
    b = _emit(1_000_000 + rnd.uniform(0, T2), T2, D, rnd.uniform(-800, 800), 0.05, rnd)
    o = _obs(ch, a, "X", -30, rnd)
    o["frames"] += _obs(ch, b, "Y", -30 - rnd.uniform(3, 25), rnd)["frames"]
    o["frames"].sort(key=lambda f: f["t"])
    return [o], {"roles": {ch: "primary"}, "devices": 2}


def overlap_one(rnd):
    T = _excl(rnd, 2000, 12000, BAD_T)
    ch = rnd.randrange(5, 80)
    D = rnd.uniform(10, 20) * 1e6
    ppm = rnd.uniform(-800, 800)
    allt = _emit(1_000_000, T, D, ppm, 0.0, rnd)
    a = [x for i, x in enumerate(allt) if i % 2 == 0 and rnd.random() > 0.05]
    b = [x for i, x in enumerate(allt) if i % 2 == 1 and rnd.random() > 0.05]
    o = _obs(ch, a, "P", -30, rnd)
    o["frames"] += _obs(ch, b, "Q", -30, rnd)["frames"]
    o["frames"].sort(key=lambda f: f["t"])
    return [o], {"roles": {ch: "primary"}, "devices": 1}


def hop_plus_copies(rnd):
    obs, truth = hopping(rnd)
    G = _excl(rnd, 30000, 300000, [(97000, 108000)])
    T = None
    used = set(truth["roles"])
    t = max(f["t"] for o in obs for f in o["frames"]) + 2e6
    base = obs[0]
    ts = [f["t"] for f in base["frames"]]
    iv = sorted(b - a for a, b in zip(ts, ts[1:]))
    T = iv[len(iv) // 4] if iv else 10000
    for _ in range(2):
        c = rnd.choice([x for x in range(5, 80) if x not in used])
        used.add(c)
        D = 10e6
        fr = [x for x in _emit(t, T, D, 0, 0.1, rnd) if (x % G) < 2 * T]
        obs.append(_obs(c, fr, "H", -35 - rnd.uniform(20, 40), rnd, 0.3))
        truth["roles"][c] = "off_channel_copy"
        t += D + 2e6
    return obs, truth


SCENARIOS = {"gated_copy": gated_copy, "ungated_copy": ungated_copy, "hopping": hopping, "intermittent": intermittent,
             "overlap_two": overlap_two, "overlap_one": overlap_one, "hop_plus_copies": hop_plus_copies}
