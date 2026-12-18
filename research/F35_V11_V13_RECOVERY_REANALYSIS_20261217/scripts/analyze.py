#!/usr/bin/env python3
"""Every number in FINDINGS.md, recomputed from the derived trial tables (which parse_ro.py / natural.py rebuild from
the raw HOPDIAG logs) and the committed HOPDIAG 3.4.1 E2 table.

  python3 analyze.py DERIVED_DIR E2_CSV OUT_DIR
"""
import collections, csv, itertools, json, os, random, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rxmodel import channel_at
from predict import latency_anchor_loss, latency_blackout

S = 3.97
V13_ORDER = {'08 00 B1': 'DESC', '08 00 8E': 'ASC', '08 00 92': 'ASC', '09 00 91': 'ASC', '08 00 97': 'REV', '08 00 93': 'REV',
             '08 05 92': 'REV', '2F 00 3D': 'TABLE', '08 00 90': 'TABLE', '08 00 94': 'TABLE', '08 00 8F': 'REV',
             '08 00 91': 'DESC', '08 00 95': 'DESC', '08 00 96': 'ASC'}
DIRECT = ['08 00 B1', '08 00 8E', '08 00 92', '09 00 91']
LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a); LOG.append(s); print(s)


def load(d):
    ro = [x for x in csv.DictReader(open(os.path.join(d, 'retain_one_trials_rebuilt.csv')))]
    nm = list(csv.DictReader(open(os.path.join(d, 'natural_migrations.csv'))))
    gh = list(csv.DictReader(open(os.path.join(d, 'natural_anchor_gap_histogram.csv'))))
    return ro, nm, gh


def eligible(ro):
    """Retain-one trials comparable across orders: comp 1, cut 502-504 slots, no probe, kept channel is not the anchor,
    a reply on the kept channel within the stored opportunities."""
    out = []
    for x in ro:
        if x['status'] == 'ok' and x['probe'] == '0' and x['cut_len'] in ('502', '504') and x['first_reply_ms']:
            out.append(x)
    return out


def main():
    d, e2path, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    ro, nm, gh = load(d)
    allro = [x for x in ro]
    R = eligible(ro)
    say('== Inventory of rebuilt retain-one cuts')
    say('  all cuts', len(allro), '| status', dict(collections.Counter(x['status'] for x in allro)))
    say('  comparable (comp 1, cut 502-504, no probe, non-anchor kept, replied):', len(R))
    say('  excluded:', dict(collections.Counter(
        ('anchor kept' if x['status'] == 'anchor kept' else 'probe' if x['probe'] != '0' else
         'cut 998-1000 (targeted 8F/91 sessions)' if x['cut_len'] not in ('502', '504') else 'other') for x in allro if x not in R)))

    # ---- 1. reproduce the four direct identity differences, two time references ---------------------------
    say('== 1. V13 - V11 retain-one first-reply latency, step-balanced per identity (equal weight to RX steps 1-3)')
    rows = []
    for ref in ('cut start (Grok)', 'last anchor packet'):
        diffs = []; mdiffs = []
        for idn in DIRECT:
            o13 = V13_ORDER[idn]
            per = {}; perm = {}
            for arm in ('TABLE', o13):
                by = collections.defaultdict(list)
                for x in R:
                    if x['ident'] == idn and x['order'] == arm:
                        L = float(x['first_reply_ms']) - (0 if ref.startswith('cut') else float(x['last_anchor_tx_ms']))
                        by[x['rx_step']].append(L)
                per[arm] = {j: st.mean(v) for j, v in by.items()}
                perm[arm] = {j: st.median(v) for j, v in by.items()}
            dm = st.mean(per[o13][j] - per['TABLE'][j] for j in '123')
            dmed = st.mean(perm[o13][j] - perm['TABLE'][j] for j in '123')
            diffs.append(dm); mdiffs.append(dmed)
            rows.append(dict(reference=ref, identity=idn, v13_order=o13, step_balanced_mean_diff_ms=round(dm, 1),
                             step_balanced_median_diff_ms=round(dmed, 1),
                             per_step_mean_diff=json.dumps({j: round(per[o13][j] - per['TABLE'][j], 1) for j in '123'})))
            say(f'  [{ref}] {idn} {o13}: mean-based {dm:+.1f} ms, median-based {dmed:+.1f} ms')
        say(f'  [{ref}] pooled (equal weight per identity): mean-based {st.mean(diffs):+.1f} ms, median-based {st.mean(mdiffs):+.1f} ms;'
            f' 4/4 identities positive: {all(v > 0 for v in diffs)}')
    write(out, 'direct_identity_differences.csv', rows)

    # ---- 2. what the latency is measured from -------------------------------------------------------------------
    say('== 2. Time from the last anchor packet to the cut start, by the anchor position in the TX tour (cut always starts at TX index 0)')
    dd = collections.defaultdict(set)
    for x in R:
        dd[x['anchor_txidx']].add(round(-float(x['last_anchor_tx_ms']), 1))
    say('  ', {k: sorted(v) for k, v in sorted(dd.items())})
    for idn in DIRECT:
        for arm in ('TABLE', V13_ORDER[idn]):
            c = collections.Counter(x['anchor_txidx'] for x in R if x['ident'] == idn and x['order'] == arm)
            say(f'  {idn} {arm:5s} anchor TX index distribution {dict(sorted(c.items()))}')

    # ---- 3. receiver step timing: catch probability per slot after the last anchor packet -------------------------
    say('== 3. Catch probability at each kept-channel opportunity before the first catch, by slots after the reference')
    tabs = []
    for ref in ('last anchor TX', 'last anchor reply'):
        for j in '123':
            h = collections.defaultdict(lambda: [0, 0])
            for x in R:
                if x['rx_step'] != j or (ref == 'last anchor reply' and not x['last_anchor_reply_ms']):
                    continue
                off = -float(x['last_anchor_tx_ms'] if ref == 'last anchor TX' else x['last_anchor_reply_ms'])
                for t, o in json.loads(x['opps']):
                    k = round((t + off) / S); h[k][0] += 1; h[k][1] += o
                    if o:
                        break
            for k in sorted(h):
                tabs.append(dict(reference=ref, rx_step=j, slot=k, opportunities=h[k][0], caught=h[k][1]))
            say(f'  [{ref}] step {j}: ' + ' '.join(f'{k}:{v[1]}/{v[0]}' for k, v in sorted(h.items()) if 8 <= k <= 4 + 10 * int(j) + 6))
    write(out, 'catch_by_slot.csv', tabs)
    say('  last anchor dwell replies (both, first only, second only, none):', dict(collections.Counter(x['last_dwell_replies'] for x in R)))
    for j in '123':
        h = collections.defaultdict(lambda: [0, 0])
        for x in R:
            if x['rx_step'] == j and x['last_dwell_replies'] == '00':
                for t, o in json.loads(x['opps']):
                    k = round((t - float(x['last_anchor_tx_ms'])) / S); h[k][0] += 1; h[k][1] += o
                    if o:
                        break
        say(f'  no reply in the last anchor dwell, step {j} (ref last anchor TX): ' + ' '.join(f'{k}:{v[1]}/{v[0]}' for k, v in sorted(h.items()) if 8 <= k <= 40))

    # ---- 4. model fit and accuracy -----------------------------------------------------------------------------
    say('== 4. Receiver model: step 1 at T0 after the last received packet, then one step every D; fitted on retain-one, tested on E2')
    RO = []
    for x in R:
        off = -float(x['last_anchor_tx_ms'])
        opps = [(t + off, o) for t, o in json.loads(x['opps'])]
        RO.append((int(x['rx_step']), opps, next(t for t, o in opps if o), x))
    CYC = [24, 39, 55, 71]; TXO = [24, 55, 39, 71]
    E2 = []
    for x in csv.DictReader(open(e2path)):
        a = int(x['anchor']); ai = TXO.index(a)
        G = int(x['gapms']) if int(x['gapms']) else int(x['cutlen']) * S
        Ltx = (7 - 2 * ai) * S + G
        post = [int(c) for c in x['post_tx'].split('/')]
        ko = round(int(x['first_reply_after_end_us']) / 1000 / S)
        E2.append((Ltx, [((CYC.index(post[k % 8]) - CYC.index(a)) % 4, Ltx + k * S) for k in range(300)], ko, x))

    def score(T0, D):
        r1 = r1b = 0
        for j, opps, obs, _ in RO:
            c = [t for t, o in opps if channel_at(t, T0, D) == j]
            r1 += bool(c) and abs(obs - c[0]) < .5
            r1b += any(abs(obs - v) < .5 for v in c[:2])
        r2 = r2b = 0
        for L, pk, ko, _ in E2:
            c = [k for k, (s_, t) in enumerate(pk) if channel_at(t, T0, D) == s_]
            r2 += c[0] == ko; r2b += ko in c[:2]
        return r1, r1b, r2, r2b
    grid = []
    for T0 in [v / 10 for v in range(360, 500, 5)]:
        for D in [v / 10 for v in range(340, 480, 5)]:
            r1, r1b, r2, r2b = score(T0, D)
            grid.append((r1, T0, D, r1b, r2, r2b))
    best = max(g[0] for g in grid)
    plateau = [g for g in grid if g[0] == best]
    say(f'  retain-one fit: best {best}/{len(RO)} trials caught at the first predicted opportunity; plateau T0 {min(g[1] for g in plateau)}-{max(g[1] for g in plateau)} ms,'
        f' D {min(g[2] for g in plateau)}-{max(g[2] for g in plateau)} ms')
    T0, D = 41.7, 39.7
    r1, r1b, r2, r2b = score(T0, D)
    say(f'  at T0 {T0} ms, D {D} ms (10 slots): retain-one {r1}/{len(RO)} first predicted, {r1b}/{len(RO)} within the first two;'
        f' E2 (independent, blackouts, not fitted) {r2}/{len(E2)} first predicted, {r2b}/{len(E2)} within two')
    pre_rate = st.mean(float(x['pre_anchor_rate']) for _, _, _, x in RO if x['pre_anchor_rate'])
    say(f'  for comparison: mean pre-cut anchor reply rate {pre_rate:.3f} (a receiver that is present still misses ~1 in 5 replies)')
    # per cell
    say('  per (RX step, TX position): observed median slots after the last anchor packet vs the model\'s first catch')
    cells = []
    for j in (1, 2, 3):
        for p in (1, 2, 3):
            v = [round(obs / S) for jj, opps, obs, x in RO if jj == j and int(x['tx_pos']) == p]
            if not v:
                continue
            kept_slots = [s for n in range(0, 12) for s in (2 * p - 1 + 8 * n, 2 * p + 8 * n)]
            pred = next(s for s in kept_slots if channel_at(s * S, T0, D) == j)
            cells.append(dict(rx_step=j, tx_pos=p, matched=(j == p), n=len(v), observed_median_slots=st.median(v),
                              model_first_catch_slot=pred, model_ms=round(pred * S, 1),
                              observed_at_model_slot=sum(1 for s in v if s == pred)))
            say(f'    step {j} pos {p}{" (matched = V13)" if j == p else "               "}: n {len(v):3d} observed median slot {st.median(v):5.1f} | model {pred} ({pred * S:.1f} ms) | exactly at model slot {sum(1 for s in v if s == pred)}/{len(v)}')
    write(out, 'model_cells.csv', cells)

    # ---- 5. spontaneous migrations in normal transmission ------------------------------------------------------
    say('== 5. Spontaneous anchor migrations during normal four-channel transmission (descriptive, not a controlled experiment)')
    for x in nm:
        x['matched'] = V13_ORDER.get(x['ident']) == x['order']
    s1 = [x for x in nm if x['rx_step'] == '1' and int(x['slots_since_old_reply']) < 60]
    a = [int(x['slots_since_old_reply']) for x in s1 if x['matched']]
    b = [int(x['slots_since_old_reply']) for x in s1 if not x['matched']]
    say(f'  migrations total {len(nm)}; to RX step 1 within 60 slots {len(s1)}')
    say(f'  matched order (V13 traversal): n {len(a)}, median {st.median(a)} slots ({st.median(a) * S:.1f} ms), mean {st.mean(a):.1f}')
    say(f'  other orders:                  n {len(b)}, median {st.median(b)} slots ({st.median(b) * S:.1f} ms), mean {st.mean(b):.1f}')
    rnd = random.Random(1); obs = st.median(a) - st.median(b); pool = a + b; cnt = 0; N = 20000
    for _ in range(N):
        rnd.shuffle(pool)
        if st.median(pool[:len(a)]) - st.median(pool[len(a):]) >= obs:
            cnt += 1
    say(f'  median difference {obs * S:+.1f} ms, one-sided permutation p {(cnt + 1) / (N + 1):.4f} (events pooled across sessions; not independent trials)')
    for p in '123':
        v = [int(x['slots_since_old_reply']) for x in s1 if x['tx_pos'] == p]
        say(f'  by TX position {p}: n {len(v)}, median {st.median(v)} slots; model first catch {next(s for n in range(12) for s in (2 * int(p) - 1 + 8 * n, 2 * int(p) + 8 * n) if channel_at(s * S, T0, D) == 1)}')
    say('  migrations by mode:', dict(collections.Counter(x['mode'] for x in nm)))

    # ---- 6. steady-state reply gaps, direct identities ------------------------------------------------------------
    say('== 6. Steady-state anchor reply gaps in normal transmission (mode 9 sessions), direct identities')
    gaps = []
    for idn in DIRECT:
        for arm in ('TABLE', V13_ORDER[idn]):
            h = collections.Counter()
            for x in gh:
                if x['ident'] == idn and x['order'] == arm and x['mode'] == '9':
                    h[int(x['gap_slots'])] += int(x['count'])
            n = sum(h.values())
            g9 = sum(v for k, v in h.items() if k >= 9) / n; g17 = sum(v for k, v in h.items() if k >= 17) / n
            gaps.append(dict(identity=idn, order=arm, replies=n, frac_gap_ge_9_slots=round(g9, 4), frac_gap_ge_17_slots=round(g17, 4), max_gap_slots=max(h)))
            say(f'  {idn} {arm:5s}: {n:6d} reply gaps, >=9 slots {g9:.4f}, >=17 slots {g17:.4f}, max {max(h)}')
    write(out, 'steady_state_gaps.csv', gaps)

    # ---- 7. predictions --------------------------------------------------------------------------------------
    say('== 7. Model predictions (exploratory): anchor-only loss and full blackout, V11 table order vs V13, per selector')
    V13_IDX = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]]
    preds = []
    for sel in range(4):
        cyc = V13_IDX[sel]
        for arm, txo in (('V11 table', [0, 1, 2, 3]), ('V13 factory', cyc)):
            al = [latency_anchor_loss(cyc, txo, an, T0, D) for an in range(4)]
            bl = [latency_blackout(cyc, txo, an, g, T0, D) for an in range(4) for g in range(160)]
            preds.append(dict(selector=sel, arm=arm, anchor_only_mean_ms=round(st.mean(al), 1), anchor_only_by_anchor=json.dumps([round(v, 1) for v in al]),
                              after_blackout_mean_ms=round(st.mean(bl), 1), after_blackout_max_ms=round(max(bl), 1)))
            say(f'  selector {sel} {arm:11s}: anchor-only loss {st.mean(al):5.1f} ms mean {[round(v, 1) for v in al]} | after a 0-635 ms blackout: mean {st.mean(bl):4.1f}, max {max(bl):4.1f} ms')
    say('  all six cyclic TX orders relative to the receiver cycle (receiver-cycle positions):')
    for perm in itertools.permutations([1, 2, 3]):
        txo = [0] + list(perm); cyc = [0, 1, 2, 3]
        al = [latency_anchor_loss(cyc, txo, an, T0, D) for an in range(4)]
        bl = [latency_blackout(cyc, txo, an, g, T0, D) for an in range(4) for g in range(160)]
        say(f'    {txo}{" = factory/V13" if txo == [0, 1, 2, 3] else ""}: anchor-only mean {st.mean(al):.1f} ms, after blackout mean {st.mean(bl):.1f} / max {max(bl):.1f} ms')
    write(out, 'model_predictions.csv', preds)

    # ---- 8. reply state across the outage -----------------------------------------------------------------------
    say('== 8. Aircraft reply state across retain-one outages')
    c = collections.Counter()
    for x in R:
        if x['last_reply_rpid'] in ('0', '1', '2', '3') and x['first_reply_rpid'] in ('0', '1', '2', '3'):
            c[(int(x['first_reply_rpid']) - int(x['last_reply_rpid'])) % 4] += 1
    say('  reply PID step, first reply after - last reply before (mod 4; 2-bit, so +1 also covers +5, +9, ...):', dict(sorted(c.items())))
    cc = collections.Counter((x['last_reply_code'], x['first_reply_code']) for x in R)
    alt = cc[('e', 's')] + cc[('s', 'e')]
    say(f'  empty/status alternation continued across the outage in {alt}/{sum(cc.values())} trials; codes {dict(cc)}')
    say('  first reply in the first / second packet of the kept dwell:', dict(collections.Counter(x['first_reply_pos_in_dwell'] for x in R)))
    say('  scheduler anomalies (O records) between 64 slots before the cut and the first reply:', sum(int(x['overruns_near_cut']) for x in R))
    open(os.path.join(out, 'summary.txt'), 'w').write('\n'.join(LOG) + '\n')


def write(out, name, rows):
    if rows:
        with open(os.path.join(out, name), 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == '__main__':
    main()
