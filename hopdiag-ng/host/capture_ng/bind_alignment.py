"""Alias exclusion for the SGF22/F35 bind stream from protocol phase order (requirement 6 of the 15:42 brief).

The bind stream repeats ONE A0 payload on a fixed slot grid (A048: 917 frames, one fingerprint), so packet identity
can never establish transmission identity: every whole-slot shift k is a candidate (AR-10). The protocol gives an
independent constraint:

  [OBS] p51-v13/buildsrc/Multiprotocol/SGF22_nrf24l01.ino: the transmitter sends A0 (`F35_send_bind(0xA0)`) until the
        aircraft answers, then a finite run of A1 (`F35_send_bind(0xA1)`, `bind_counter`), then starts flight; A0 is
        not sent again after the first A1 of a bind session.
  [OBS] A048: A1 frames continue the A0 slot grid (gaps 15,878-15,925 us around the transition).

Each receiver therefore brackets the first A1 slot B between its last observed A0 slot and its first observed A1 slot.
Two receivers observing the same session give a set of feasible slot shifts:
      k in [a1 + 1 - b2, b1 - a2 - 1]       (a = last A0 slot, b = first A1 slot, own slot numbering)
which has exactly one element when neither receiver lost a frame at the boundary. Only then is an exclusion window
(+- (P/2 - 4e) around that shift, so no other slot can fall inside it) produced for alignment.align(); the window is `validated: False`
because the assumptions below are protocol reading plus one capture, not a measurement.

Assumptions (all reported): both receivers observe the same bind session of the same transmitter; A0/A1 decoding is
correct; the A0->A1 order holds; both streams fit one slot grid with residuals below a quarter slot. Host receipt
times are NOT used (host_latency_investigation.json: 15-16 ms host clock steps on three sessions, multi-ms envelope
scatter on the others)."""
import statistics as st

PHASE = {'bind_a0': 0, 'bind_a1': 1}
PROVENANCE = ('SGF22_nrf24l01.ino F35 bind state machine (A0 until reply, then A1 run, then flight); A048 grid '
              'continuity across the A0->A1 transition; not hardware-validated for two receivers')


def _grid(obs):
    """obs: [(t_us, phase)] sorted -> (period, slots, max_residual) or (None, reason)"""
    t = [x for x, _ in obs]
    gaps = sorted(b - a for a, b in zip(t, t[1:]))
    if len(gaps) < 4:
        return None, 'fewer than five bind frames'
    g0 = gaps[len(gaps) // 10]
    single = [g for g in gaps if g <= 1.25 * g0]
    if len(single) < 3:
        return None, 'no consistent single-slot gap'
    P = st.median(single)
    s = [round((x - t[0]) / P) for x in t]
    for _ in range(2):                                   # refine the period by least squares on slot numbers
        ms, mt = st.mean(s), st.mean(t)
        sxx = sum((u - ms) ** 2 for u in s)
        if sxx <= 0: break
        P = sum((u - ms) * (v - mt) for u, v in zip(s, t)) / sxx
        a = mt - P * ms
        s = [round((x - a) / P) for x in t]
    ms, mt = st.mean(s), st.mean(t); a = mt - P * ms
    res = max(abs(x - (a + P * u)) for x, u in zip(t, s))
    if res > P / 4 or len(set(s)) != len(s):
        return None, 'frames do not fit one slot grid (max residual %.0f us)' % res
    return (P, s, res), None


def resolve(left, right, *, timestamp_error_us):
    """left/right: decoded records [{'t_us', 'class', ...}] of receivers 1 and 2 (unwrapped t_us, one epoch each).
    Returns {'status': 'resolved'|'ambiguous'|'insufficient_evidence', 'feasible_slot_shifts', 'exclusion', ...}.
    `exclusion` is an alignment.align() exclusion dict, or None when the shift is not unique."""
    out = {'method': 'sgf22-bind-phase-order/1', 'status': 'insufficient_evidence', 'exclusion': None,
           'feasible_slot_shifts': None, 'receivers': [], 'assumptions': PROVENANCE}
    grids = []
    for who, side in (('receiver-1', left), ('receiver-2', right)):
        obs = [(r['t_us'], PHASE[r['class']]) for r in side if r.get('class') in PHASE]
        g, err = _grid(obs) if obs else (None, 'no bind frames')
        if err:
            return {**out, 'reason': f'{who}: {err}'}
        P, slots, resid = g
        a0 = [u for u, (_, ph) in zip(slots, obs) if ph == 0]
        a1 = [u for u, (_, ph) in zip(slots, obs) if ph == 1]
        info = {'receiver': who, 'period_us': round(P, 3), 'grid_max_residual_us': round(resid, 1),
                'a0_frames': len(a0), 'a1_frames': len(a1),
                'last_a0_slot': max(a0) if a0 else None, 'first_a1_slot': min(a1) if a1 else None}
        out['receivers'].append(info)
        if a0 and a1 and max(a0) > min(a1):
            return {**out, 'status': 'insufficient_evidence',
                    'reason': f'{who}: an A0 frame follows an A1 frame (two sessions or a decode error)'}
        if not a0 or not a1:
            return {**out, 'reason': f'{who}: the A0->A1 transition was not observed'}
        grids.append((P, obs, slots, max(a0), min(a1)))
    (P1, o1, s1, a1_, b1), (P2, o2, s2, a2_, b2) = grids
    if abs(P1 - P2) > 0.001 * P1:
        return {**out, 'reason': 'the two receivers disagree on the slot period by more than 1000 ppm'}
    lo, hi = a1_ + 1 - b2, b1 - a2_ - 1
    out['feasible_slot_shifts'] = list(range(lo, hi + 1))
    if hi < lo:
        return {**out, 'status': 'insufficient_evidence', 'reason': 'the boundary brackets do not overlap'}
    if hi > lo:
        return {**out, 'status': 'ambiguous',
                'reason': '%d feasible slot shifts: a boundary frame was lost on at least one receiver' % (hi - lo + 1)}
    k = lo                                               # receiver-1 slot = receiver-2 slot + k
    m2 = {u: t for u, (t, _) in zip(s2, o2)}
    common = [(t, m2[u - k]) for u, (t, _) in zip(s1, o1) if u - k in m2]
    if not common:
        return {**out, 'status': 'insufficient_evidence', 'reason': 'no slot observed by both receivers at the shift'}
    c = st.median([t2 - t1 for t1, t2 in common])
    # Observed repeats of one fingerprint can be as short as P - 4e, and align() needs the whole window
    # (2*hw + 4e) to be shorter than every observed repeat, so hw < P/2 - 4e.
    hw = P1 / 2 - 4 * timestamp_error_us - 1
    if hw <= 0:
        return {**out, 'reason': 'declared timestamp error too large for a half-slot exclusion window'}
    out.update(status='resolved', slot_shift=k, shared_slots=len(common),
               reason='both receivers observed the A0->A1 boundary on adjacent slots',
               exclusion={'offset_us': c, 'half_width_us': hw, 'validated': False,
                          'basis': 'protocol phase order: SGF22 A0->A1 boundary on both receivers (slot shift %d)' % k,
                          'provenance': PROVENANCE})
    return out
