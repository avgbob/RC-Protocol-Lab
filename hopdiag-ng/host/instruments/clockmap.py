#!/usr/bin/env python3
"""Clock maps between instruments, fitted from events both of them saw (deterministic, no hardware sync assumed).

  t_b = offset + (1 + rate) * t_a      (microseconds, after unwrapping)

Pairs come from a key match (e.g. the F35 packet counter and channel) inside a coarse window given by host receive
times, which only resolve ambiguity and are never used as measurements. Fit: least squares, then repeated rejection
of pairs beyond max(5 * MAD, floor_us) of the median residual; the rejected pairs are reported, not hidden.

What the map cannot give: the constant part made of the transmitter's command-to-air latency and the receiver's
demodulator delay. Offsets are therefore "instrument B timestamp minus instrument A timestamp for the same packet",
not one-way latencies.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ClockMap:
    offset_us: float
    rate: float            # (1 + rate) scale; rate in ppm = rate * 1e6
    n_used: int
    n_rejected: int
    rms_us: float
    max_abs_us: float
    t_a0: float            # fit centred here for numerical stability

    def map(self, t_a: float) -> float:
        return self.offset_us + (t_a - self.t_a0) * (1.0 + self.rate) + self.t_a0

    def summary(self) -> str:
        return ("offset %+.1f us at t_a0, rate %+.2f ppm, %d pairs (%d rejected), residual rms %.2f us max %.2f us"
                % (self.offset_us, self.rate * 1e6, self.n_used, self.n_rejected, self.rms_us, self.max_abs_us))


def _lsq(pairs, t0):
    n = len(pairs)
    sx = sum(a - t0 for a, _ in pairs); sy = sum(b - a for a, b in pairs)
    sxx = sum((a - t0) ** 2 for a, _ in pairs); sxy = sum((a - t0) * (b - a) for a, b in pairs)
    den = n * sxx - sx * sx
    rate = (n * sxy - sx * sy) / den if den else 0.0
    off = (sy - rate * sx) / n
    return off, rate


def fit(pairs: list[tuple[float, float]], floor_us: float = 20.0, rounds: int = 5) -> ClockMap:
    """pairs: (t_a, t_b) of the same events. Needs >= 3 pairs."""
    if len(pairs) < 3:
        raise ValueError("clock map needs at least 3 matched events")
    t0 = sorted(a for a, _ in pairs)[len(pairs) // 2]
    used = list(pairs)
    for _ in range(rounds):
        off, rate = _lsq(used, t0)
        res = [(b - a) - (off + rate * (a - t0)) for a, b in used]
        med = sorted(res)[len(res) // 2]
        mad = sorted(abs(r - med) for r in res)[len(res) // 2]
        lim = max(5 * 1.4826 * mad, floor_us)
        keep = [p for p, r in zip(used, res) if abs(r - med) <= lim]
        if len(keep) == len(used) or len(keep) < 3:
            break
        used = keep
    off, rate = _lsq(used, t0)
    res = [(b - a) - (off + rate * (a - t0)) for a, b in used]
    rms = (sum(r * r for r in res) / len(res)) ** 0.5
    return ClockMap(off, rate, len(used), len(pairs) - len(used), rms, max(abs(r) for r in res), t0)


def match(events_a, events_b, window_ns: int = 50_000_000):
    """events_*: iterables of (key, device_us, host_ns). Pairs each B event with the A event of the same key whose
    host time is nearest, within window_ns; B events with no or two equally near candidates are left out."""
    by_key: dict = {}
    for k, t, h in events_a:
        by_key.setdefault(k, []).append((h, t))
    pairs, unmatched = [], 0
    for k, t, h in events_b:
        cands = sorted((abs(h - ha), ta) for ha, ta in by_key.get(k, []) if abs(h - ha) <= window_ns)
        if not cands or (len(cands) > 1 and cands[0][0] == cands[1][0]):
            unmatched += 1
            continue
        pairs.append((cands[0][1], t))
    return pairs, unmatched


def f35_key(payload: bytes, channel: int, hops: list[int]):
    """F35 flight packet -> packet counter 0..119 from byte 0 and the hop index of its channel (V13 layout:
    p0 = ((pc >> 1) & 0x3C) | (pc & 1) | seq_high << 7; channel = hops[(pc >> 1) & 3]). None if not decodable."""
    if len(payload) != 9 or channel not in hops:
        return None
    p0 = payload[0]
    pc = ((p0 & 0x3C) << 1) | (hops.index(channel) << 1) | (p0 & 1)
    return pc if pc < 120 else None
