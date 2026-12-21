"""Two-receiver alignment for the live experiment and its evidence (hdng-dual-alignment/1).

Glue between decoded receiver records and the generic engine (alignment.py) plus the SGF22 phase-order exclusion
(bind_alignment.py). Everything that is an assumption is declared here once, with provenance, and is reported as a
condition in every result: no bound below is validated, so no result can be `valid`, and a `conditional` result never
authorises retuning (experiment_live.py).

Declared bounds (requirement 8: validated in alignment.align; requirement 1: none treated as a hardware bound):
  TIMESTAMP_ERROR_US 100  covers the full single-receiver A0 grid residual range of A048 (-98..+76 us) as if all of it
                          were receiver-side error (hypothesis H-RX); a_0 sequence context analysis cannot exclude H-RX.
                          This replaces Codex's unsupported 10 us; it is an assumption, not a measurement.
  DRIFT_BOUND_PPM   200   assumption; measured device-vs-host rates in the preserved transcripts are -47..+12 ppm
                          (host_latency_investigation.json), host and device both being crystal clocks.
Host receipt times are reported as a DIAGNOSTIC only (host_coarse_diagnostic): three preserved sessions have a 15-16 ms
host clock step and the others multi-ms envelope scatter, so host time cannot exclude a 15.9 ms alias today."""
from collections import deque

from alignment import align, freshness, offset_at          # noqa: F401  (offset_at re-exported for consumers)
from bind_alignment import resolve
from clock import ClockMap, WRAP, HALF
from frames import decode_line

FORMAT = 'hdng-dual-alignment/1'
TIMESTAMP_ERROR = {'value': 100, 'validated': False,
                   'provenance': 'assumption covering the A048 single-receiver A0 grid residual range -98..+76 us '
                                 '(a048_grid_residuals.json, a0_sequence_context.json); two-receiver error unmeasured'}
DRIFT_BOUND = {'value': 200, 'validated': False,
               'provenance': 'assumption; preserved transcripts show device-vs-host rates of -47..+12 ppm '
                             '(host_latency_investigation.json); receiver-vs-receiver rate unmeasured'}
BIND_CLASSES = ('bind_a0', 'bind_a1')
WINDOW = 2048                  # rolling observations per receiver in the live monitor (requirement 7)
FRESH_US = 2_000_000           # a live result without an anchor in the last 2 s of receiver-1 time is stale


def fingerprints(records):
    return [{'t_us': r['t_us'], 'fingerprint': r['address'] + ':' + r['payload']} for r in records
            if r.get('class') in BIND_CLASSES and r.get('address') and r.get('payload')]


def compute(rec1, rec2, *, newest_t1_us=None):
    """rec1/rec2: decoded records with unwrapped t_us of ONE clock epoch each -> evidence dict"""
    phase = resolve(rec1, rec2, timestamp_error_us=TIMESTAMP_ERROR['value'])
    res = align(fingerprints(rec1), fingerprints(rec2), timestamp_error_us=TIMESTAMP_ERROR,
                drift_bound_ppm=DRIFT_BOUND, exclusion=phase['exclusion'])
    if newest_t1_us is not None:
        res = freshness(res, newest_t1_us, FRESH_US)
    res['alias_exclusion'] = {k: phase.get(k) for k in ('method', 'status', 'reason', 'feasible_slot_shifts',
                                                         'slot_shift', 'receivers')}
    res['authorises_automatic_action'] = res['status'] == 'valid'
    # Each receiver's own observation range, in its OWN clock: the GUI draws two separate timelines from this and maps
    # one onto the other only for an accepted (valid/conditional) result.
    res['receivers_observed'] = [{'clock': f'receiver-{n}', 'bind_frames': len(rec),
                                  'first_t_us': rec[0]['t_us'] if rec else None,
                                  'last_t_us': rec[-1]['t_us'] if rec else None}
                                 for n, rec in ((1, [r for r in rec1 if r.get('class') in BIND_CLASSES]),
                                                (2, [r for r in rec2 if r.get('class') in BIND_CLASSES]))]
    return res


class Rolling:
    """Per-receiver rolling window of decoded bind records: 32-bit unwrap, epoch tracking, bounded size."""

    def __init__(self, size=WINDOW):
        self.recs = deque(maxlen=size)
        self.epoch = None; self.prev = None; self.base = 0; self.resets = 0; self.dropped = 0

    def add(self, rec, decoded):
        if decoded.get('class') not in BIND_CLASSES or 't_us' not in decoded:
            return
        ep = rec.get('epoch')
        if self.epoch is not None and ep != self.epoch:   # a new connection epoch may restart the counter
            self.recs.clear(); self.prev = None; self.base = 0; self.resets += 1
        self.epoch = ep
        t = decoded['t_us'] % WRAP
        if self.prev is not None and t < self.prev and self.prev - t > HALF:
            self.base += WRAP
        self.prev = t
        u = self.base + t
        if self.recs and u <= self.recs[-1]['t_us']:      # out-of-order or repeated stamp: never silently reorder
            self.dropped += 1
            return
        if len(self.recs) == self.recs.maxlen:
            self.dropped += 1
        self.recs.append({**decoded, 't_us': u})


def from_segment(frames):
    """segment frames (segments.py: dev_us unwrapped, epoch, text) -> (records, error)"""
    eps = {f.get('epoch') for f in frames}
    if len(eps) > 1:
        return None, 'receiver changed clock epoch during the capture'
    out = []
    for f in frames:
        d = decode_line(f['text'])
        if d.get('class') in BIND_CLASSES:
            out.append({**d, 't_us': f['dev_us']})
    out.sort(key=lambda r: r['t_us'])
    return out, None


def post_hoc(frames1, frames2):
    """Full-capture alignment for the evidence record (both receivers' action segments)."""
    r1, e1 = from_segment(frames1); r2, e2 = from_segment(frames2)
    if e1 or e2:
        res = align([], [], timestamp_error_us=TIMESTAMP_ERROR, drift_bound_ppm=DRIFT_BOUND)
        return {**res, 'status': 'invalid', 'reason': e1 or e2, 'authorises_automatic_action': False}
    return compute(r1, r2)


def host_coarse_diagnostic(frames1, frames2, *, period_us=15919, timestamp_error_us=TIMESTAMP_ERROR['value']):
    """Host-receipt-time coarse offset (requirement 2). DIAGNOSTIC ONLY: never passed to align().
    host - device = offset + transport delay >= offset; each receiver's lower envelope gives offset + its minimum
    delay. The coarse receiver-2-minus-receiver-1 offset is therefore wrong by (dmin1 - dmin2), which no preserved
    evidence bounds. Reported: the estimate, each envelope's scatter, the host clock step, and the differential minimum
    delay that would have to hold for host time to exclude a whole-slot alias."""
    out = {'use': 'diagnostic only; not an input to any alignment decision'}
    maps, quanta = [], []
    for fr in (frames1, frames2):
        pts = [(f['dev_us'], f['host_t']) for f in fr if f.get('host_t') is not None]
        if len(pts) < 20:
            return {**out, 'status': 'insufficient_evidence', 'reason': 'fewer than 20 host-stamped frames'}
        cm = ClockMap(pts, window_s=1.0)
        steps = sorted({round((b - a) * 1e6) for (_, a), (_, b) in zip(pts, pts[1:]) if b > a})
        scatter = max((abs(y - (cm.a + cm.b * x)) for x, y in cm.used), default=0.0) * 1e6
        maps.append((cm, scatter)); quanta.append(steps[0] if steps else None)
    (m1, s1), (m2, s2) = maps
    mid = (frames1[0]['dev_us'] + frames1[-1]['dev_us']) // 2
    t2, _ = m2.dev_of(m1.host_of(mid))
    margin = period_us / 2 - 4 * timestamp_error_us - s1 - s2 - sum(q or 0 for q in quanta)
    return {**out, 'status': 'diagnostic', 'coarse_offset_us': None if t2 is None else t2 - mid,
            'envelope_scatter_us': [round(s1), round(s2)], 'host_clock_smallest_step_us': quanta,
            'required_differential_min_delay_us': round(margin) if margin > 0 else None,
            'interpretation': ('host time could exclude whole-slot aliases only if |dmin1 - dmin2| < %s us; unmeasured'
                               % round(margin)) if margin > 0 else
                              'host clock resolution and envelope scatter already exceed half a slot: host time '
                              'cannot exclude whole-slot aliases in this capture'}
