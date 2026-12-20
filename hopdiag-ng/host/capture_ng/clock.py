"""Device time and host time (HOPDIAG-NG M1 stage 2).

Two clocks are involved and neither may stand in for the other:
  * module time: the 32-bit microsecond counter stamped on every @raw line when the radio delivered the frame. It
    wraps every 2^32 us (71.6 min). It is the only clock that says when something was on the air.
  * host time: the monotonic clock of the computer, used for what happens on the host (instruction shown, button
    pressed, NOW shown) and stamped by the reader on every line when its last byte was read.

The firmware (hdrx 0.3.1) reports no device time in `info` or anywhere else, so the map between the two is built from
the @raw lines themselves: for each line, host_receive - device_time = offset + transport delay, the delay is never
negative, and the smallest values over a stretch of time (the lower envelope) follow offset + the shortest delay. A
straight line through the envelope minima of consecutive windows gives offset and relative clock rate. Lines that sat in
a buffer while the host was not reading (the old engine's decode stalls) have large delays and do not move the envelope.

Limitations, stated with every mapped time as an uncertainty:
  * the shortest transport delay itself is unknown (USB full-speed polling: of the order of a millisecond). The mapped
    device time of a host event is therefore early by up to `latency_bound_s` (default 5 ms); consumers that must not
    let a pre-event frame through add that bound as a guard after the event;
  * where no @raw lines arrive near an event (receiver idle, nothing on the channel), the map is extrapolated: the
    uncertainty grows by `drift_bound_ppm` (default 200 ppm, far above crystal tolerance) times the distance to the
    nearest anchor; beyond `max_extrapolation_s` the map refuses (None) rather than guess;
  * each connection epoch has its own map: a reconnect may follow a module reset, which restarts the counter.
A firmware time reference (architecture item RX-15, an `info` field with the counter value) would remove the second
limitation; it is not needed for M1 because captures always carry @raw lines around their boundaries."""
from __future__ import annotations

WRAP = 1 << 32
HALF = 1 << 31


def unwrap(stamps_with_host):
    """[(device_us_32bit, host_t), ...] in arrival order -> unwrapped device microseconds (int). A backwards step of more
    than half the range is a wrap; for long silences the host time decides how many wraps happened (k chosen so that
    the device advance best matches the host advance)."""
    out = []
    prev_u = prev_h = None
    for d, h in stamps_with_host:
        if prev_u is None:
            u = d
        else:
            base = prev_u - (prev_u % WRAP)
            cand = base + d
            dh = (h - prev_h) * 1e6 if h is not None and prev_h is not None else None
            if dh is not None and dh > HALF:
                # long silence: pick the wrap count that fits the host clock
                k = round((prev_u + dh - cand) / WRAP)
                u = cand + k * WRAP
            else:
                u = cand
                if u < prev_u - HALF:
                    u += WRAP
                elif u > prev_u + HALF:          # an out-of-order line just after a wrap
                    u -= WRAP
        out.append(u)
        prev_u, prev_h = u, h
    return out


class ClockMap:
    """host time <-> unwrapped device time for one connection epoch, from (device_us, host_t) anchor points"""

    def __init__(self, points, window_s=2.0, latency_bound_s=0.005, drift_bound_ppm=200.0, max_extrapolation_s=600.0):
        pts = sorted((d / 1e6, h) for d, h in points)
        self.n_points = len(pts)
        self.latency_bound_s = latency_bound_s
        self.drift_bound = drift_bound_ppm * 1e-6
        self.max_extrapolation_s = max_extrapolation_s
        self.ok = len(pts) >= 1
        self.minima = []                         # (device_s, host - device) lower envelope per window
        if not self.ok:
            return
        w0 = pts[0][0]
        cur = None
        for ds, h in pts:
            wi = int((ds - w0) // window_s)
            o = h - ds
            if cur is None or cur[0] != wi:
                if cur:
                    self.minima.append((cur[1], cur[2]))
                cur = [wi, ds, o]
            elif o < cur[2]:
                cur[1], cur[2] = ds, o
        self.minima.append((cur[1], cur[2]))
        # robust line through the minima: least squares, then drop minima more than 3 ms above the line, refit
        sel = list(self.minima)
        for _ in range(3):
            self.a, self.b = _fit(sel)
            keep = [(x, y) for x, y in sel if y - (self.a + self.b * x) < 0.003]
            if len(keep) == len(sel) or len(keep) < 2:
                break
            sel = keep
        self.used = sel
        res = [y - (self.a + self.b * x) for x, y in sel]
        self.resid_s = max((abs(r) for r in res), default=0.0)
        self.anchor_lo = pts[0][0]
        self.anchor_hi = pts[-1][0]
        self._anchors = [x for x, _ in self.minima]

    # host = device + offset(device);  offset(device) = a + b * device
    def host_of(self, dev_us):
        ds = dev_us / 1e6
        return ds + self.a + self.b * ds

    def dev_of(self, host_t):
        """(device_us, uncertainty_s) for a host-side event, or (None, None) when the map cannot say"""
        if not self.ok:
            return None, None
        ds = (host_t - self.a) / (1.0 + self.b)
        dist = self._distance(ds)
        if dist > self.max_extrapolation_s:
            return None, None
        unc = self.resid_s + self.latency_bound_s + self.drift_bound * dist
        return int(round(ds * 1e6)), unc

    def _distance(self, ds):
        """seconds from ds to the nearest envelope anchor"""
        if not self._anchors:
            return float("inf")
        import bisect
        i = bisect.bisect_left(self._anchors, ds)
        c = []
        if i < len(self._anchors):
            c.append(abs(self._anchors[i] - ds))
        if i:
            c.append(abs(ds - self._anchors[i - 1]))
        return min(c)

    def delay_of(self, dev_us, host_t):
        """how long a line waited between the radio and the host read (seconds, envelope-relative)"""
        return host_t - self.host_of(dev_us)

    def summary(self):
        return {"points": self.n_points, "windows": len(self.minima), "used": len(getattr(self, "used", [])),
                "rate_ppm": round(self.b * 1e6, 2) if self.ok else None, "resid_ms": round(self.resid_s * 1e3, 3) if self.ok else None,
                "latency_bound_ms": self.latency_bound_s * 1e3, "drift_bound_ppm": self.drift_bound * 1e6}


def _fit(xy):
    n = len(xy)
    if n == 1:
        return xy[0][1], 0.0
    mx = sum(x for x, _ in xy) / n
    my = sum(y for _, y in xy) / n
    sxx = sum((x - mx) ** 2 for x, _ in xy)
    if sxx <= 0:
        return my, 0.0
    b = sum((x - mx) * (y - my) for x, y in xy) / sxx
    return my - b * mx, b
