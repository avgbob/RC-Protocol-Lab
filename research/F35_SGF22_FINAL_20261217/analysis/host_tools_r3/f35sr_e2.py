#!/usr/bin/env python3
"""HOPDIAG3.4.1 experiment E2 analysis (declared 2026-12-17 16:05, amendment 1 16:00).
  f35sr_e2.py GAPSCAN.csv --cycle 24-39-55-71 [--perm 20000]
Input: f35sr_gapscan.py output for the E2 sessions. Valid trials only (firmware reason 0; frozen trials also need the
L record tx_complete = 1). Steps = cycle steps from the pre-interruption anchor to the first-reply channel.
E2a: Kendall tau(duration, steps) over frozen trials, one-sided, durations permuted within (anchor, resume slot) strata.
E2b: matched durations 32/8, 64/16, 95/24: T = sum |mean steps frozen - mean steps advancing|, state labels permuted
within (pair, anchor, resume slot) strata, two-sided. Holm over E2a and E2b."""
import argparse, collections, csv, random, statistics

SLOT = 3970


def ktau(x, y):
    c = d = 0
    for i in range(len(x)):
        for j in range(i + 1, len(x)):
            s = (x[i] - x[j]) * (y[i] - y[j])
            c += s > 0; d += s < 0
    n = len(x) * (len(x) - 1) / 2
    return (c - d) / n if n else 0.0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('csv'); ap.add_argument('--cycle', required=True); ap.add_argument('--perm', type=int, default=20000)
    a = ap.parse_args(); cyc = [int(c) for c in a.cycle.split('-')]; random.seed(20261217)
    rows = list(csv.DictReader(open(a.csv))); tr = []; excl = collections.Counter()
    for r in rows:
        if r['probe'] not in ('0', ''): continue
        frozen = r['gapms'] != '0'
        if r['reason'] != '0': excl['invalid reason ' + r['reason']] += 1; continue
        if frozen and r['L_tx_complete'] != '1': excl['frozen without L tx_complete=1'] += 1; continue
        if not r['first_reply_ch'] or not r['anchor']: excl['no reply / no anchor'] += 1; continue
        an, ch = int(r['anchor']), int(r['first_reply_ch'])
        if an not in cyc or ch not in cyc: excl['channel outside the cycle'] += 1; continue
        dur = int(r['gapms']) if frozen else round(int(r['cutlen']) * SLOT / 1000)
        tx = [int(c) for c in r['post_tx'].split('/')]
        resume_slot = 0 if frozen else int(r['cutlen']) % 8
        first_opp = {c: tx.index(c) for c in set(tx)}             # slot index of the first transmission on each channel after resume
        lat = int(r['first_reply_after_end_us']); opp_t = first_opp[ch] * SLOT
        tr.append(dict(state='frozen' if frozen else 'advancing', dur=dur, anchor=an, resume_slot=resume_slot, steps=(cyc.index(ch) - cyc.index(an)) % 4,
                       ch=ch, lat_ms=lat / 1000, lat_after_first_opp_ms=(lat - opp_t) / 1000, silence_ms=(int(r['last_reply_before_end_us']) + lat) / 1000,
                       post_tx='/'.join(map(str, tx))))
    print('valid trials', len(tr), 'excluded', dict(excl))
    print('resume slot positions:', collections.Counter((t['state'], t['resume_slot']) for t in tr))
    print('\nper condition: steps / first-reply channel / latency after resume (ms) / latency after the first opportunity on that channel (ms) / silence (ms)')
    g = collections.defaultdict(list)
    for t in tr: g[(t['state'], t['dur'])].append(t)
    for k in sorted(g, key=lambda k: (k[1], k[0])):
        v = g[k]
        print(f'  {k[0]:9} {k[1]:3} ms: steps {[x["steps"] for x in v]} ch {[x["ch"] for x in v]} anchor {[x["anchor"] for x in v]} '
              f'lat {[round(x["lat_ms"], 1) for x in v]} after-opp {[round(x["lat_after_first_opp_ms"], 1) for x in v]} silence {[round(x["silence_ms"]) for x in v]}')
    # E2a
    fz = [t for t in tr if t['state'] == 'frozen']
    obs = ktau([t['dur'] for t in fz], [t['steps'] for t in fz])
    strata = collections.defaultdict(list)
    for i, t in enumerate(fz): strata[(t['anchor'], t['resume_slot'])].append(i)
    ge = 0
    for _ in range(a.perm):
        d = [t['dur'] for t in fz]
        for ix in strata.values():
            vals = [d[i] for i in ix]; random.shuffle(vals)
            for i, v in zip(ix, vals): d[i] = v
        ge += ktau(d, [t['steps'] for t in fz]) >= obs - 1e-12
    pa = (ge + 1) / (a.perm + 1)
    print(f'\nE2a frozen duration vs steps: n {len(fz)}, Kendall tau {obs:.3f}, one-sided permutation p {pa:.4g} (within anchor x resume-slot strata)')
    # E2b
    pairs = {32: 32, 64: 64, 95: 95}
    adv_map = {8: 32, 16: 64, 24: 95}
    pt = []
    for t in tr:
        key = t['dur'] if t['state'] == 'frozen' else None
        if t['state'] == 'advancing':
            key = {32: 32, 64: 64, 95: 95}.get(t['dur'])
        if key in pairs: pt.append(dict(t, pair=key))

    def T(lbl):
        s = 0.0
        for p in pairs:
            f = [x['steps'] for x, l in zip(pt, lbl) if x['pair'] == p and l == 'frozen']
            v = [x['steps'] for x, l in zip(pt, lbl) if x['pair'] == p and l == 'advancing']
            if f and v: s += abs(statistics.mean(f) - statistics.mean(v))
        return s
    lbl0 = [x['state'] for x in pt]; tobs = T(lbl0)
    st = collections.defaultdict(list)
    for i, x in enumerate(pt): st[(x['pair'], x['anchor'], x['resume_slot'])].append(i)
    ge = 0
    for _ in range(a.perm):
        l = lbl0[:]
        for ix in st.values():
            vals = [l[i] for i in ix]; random.shuffle(vals)
            for i, v in zip(ix, vals): l[i] = v
        ge += T(l) >= tobs - 1e-12
    pb = (ge + 1) / (a.perm + 1)
    print(f'E2b frozen vs advancing at matched durations: n {len(pt)}, T {tobs:.3f} steps, two-sided permutation p {pb:.4g} (within pair x anchor x resume-slot strata)')
    print('   strata with both states:', sum(1 for ix in st.values() if len({lbl0[i] for i in ix}) == 2), 'of', len(st))
    ps = sorted([('E2a', pa), ('E2b', pb)], key=lambda x: x[1])
    holm = {}
    for i, (n, p) in enumerate(ps): holm[n] = max(min(1, p * (2 - i)), holm.get(ps[i - 1][0], 0) if i else 0)
    print('Holm-adjusted:', {k: round(v, 4) for k, v in holm.items()})


if __name__ == '__main__':
    main()
