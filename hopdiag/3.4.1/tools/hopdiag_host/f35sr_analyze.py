#!/usr/bin/env python3
"""HOPDIAG3.3 Mode S retain-one (Compl 1): Pascal's single-channel test, scored from the per-slot W records.

  f35sr_analyze.py LOG [--csv out.csv]

For every trial the exact cut instant is the first slot marked suppressed ('S'); nothing is discarded. Condition 0 (no
suppression) gives a pseudo-cut at the first measured slot: the same quantities with nothing cut (the baseline).
Per trial: identity, transmitted order, initial anchor (most replies in the 16 tours before the cut), slots since the
last reply before the cut, retained channel (absolute) and its position after the anchor in the TRANSMITTED order,
opportunities on the retained channel, opportunities missed before the first reply, time to first reply, replies during
the cut and on which channel, longest outage, resulting anchor after resume, time to first reply after resume and to
stable telemetry (4 consecutive tours with a reply), migration direction in the transmitted, ascending and descending
orders. Time = slots x 3.97 ms. Exploratory description; trial = unit of analysis.
"""
import argparse, collections, csv, statistics, sys

SLOT_MS = 3.97


def lines(path):
    for ln in open(path, errors='replace'):
        if ln.startswith('#'): continue
        ln = ln.rstrip('\n')
        if ' ' in ln[:30] and ln[:4].isdigit(): ln = ln.split(' ', 1)[1]       # raw log: timestamp prefix
        ln = ln.rsplit('*', 1)[0]
        if ln: yield ln.split(',')


def load(path):
    sessions = []; cur = None; bound = None; row = None
    for f in lines(path):
        t = f[0]
        if t == 'F' and len(f) > 10:        # 3.4.1: identity, derived row, override, transmitted row
            row = dict(derived=f[8], override=f[9], tx=f[10])
            if cur is not None and not cur['W']: cur['row'] = row    # row in force at session start (later F records belong to what follows)
        if t == 'B' and len(f) > 7 and f[6] == 'ack':
            # full identity from the bind record: id0, id1 (3.4: last field; absent before 3.4 -> '??'), id2
            bound = f'{f[4]} {f[8] if len(f) > 8 else "??"} {f[5]}'
        if t == 'C' and len(f) > 12:
            cur = dict(mode=int(f[3]), ident=int(f[4]), order=int(f[5]), comp=int(f[8]), id2=f[12], W=[], T={}, M=[], Q={}, full=bound, row=row)
            sessions.append(cur)
        elif cur is None: continue
        elif t == 'W' and len(f) > 18: cur['W'].append(f)
        elif t == 'T' and len(f) > 6: cur['T'][int(f[2])] = f
        elif t == 'M': cur['M'].append(f)
        elif t == 'D' and len(f) >= 11:      # 3.4 cut definition: idx, comp, cond, anchor rank, kept (0-3, 8 none, 255 no cut), cutlen, phase, probe, gapms
            cur['Q'][int(f[2])] = dict(comp=int(f[3]), cond=int(f[4]), arank=int(f[5]), kept=int(f[6]), cutlen=int(f[7]),
                                       phase=int(f[8]), probe=int(f[9]), gapms=int(f[10]))
    return [s for s in sessions if s['mode'] == 9 and s['comp'] in (1, 2)]


def slots_of(ws):
    out = []
    for f in ws:
        tx = f[11].split('/'); iv = f[13]; code = f[14]; st = int(f[4])
        dev = [int(v) for v in f[19].split('/')] if len(f) > 19 else [0] * 8
        t0 = int(f[10])
        for i in range(8): out.append(dict(tx=int(tx[i]), iv=iv[i], rep=code[i] in 'es', state=st, trial=int(f[3]), dev=dev[i], t=t0 + i * 3970))
    return out


def tx_order(ws):
    """channels in transmitted order (one tour, dwell = 2 slots), from a tour without suppression"""
    c = collections.Counter()
    for f in ws:
        if 'S' in f[13] or f[4] not in ('3', '4'): continue          # trial tours only (acquisition runs in table order)
        tx = [int(x) for x in f[11].split('/')]
        seq = tuple(tx[i] for i in range(0, 8, 2))
        if len(set(seq)) == 4: c[seq] += 1
    return list(c.most_common(1)[0][0]) if c else None           # the session's order (its first tour may still be table)


def anchor_of(sl):
    c = collections.Counter(s['tx'] for s in sl if s['rep'] and s['tx'])
    return c.most_common(1)[0][0] if c else None


def pos_after(order, a, b):
    if order is None or a not in order or b not in order: return None
    return (order.index(b) - order.index(a)) % 4


def analyze_session(s, sidx=0):
    sl = slots_of(s['W']); rows = []
    order = tx_order(s['W']); asc = sorted(order) if order else None; desc = list(reversed(asc)) if asc else None
    by_trial = collections.defaultdict(list)
    for i, x in enumerate(sl): by_trial[x['trial']].append(i)
    for tidx, T in sorted(s['T'].items()):
        idxs = by_trial.get(tidx)
        if not idxs: continue
        cond = int(T[5]); first = idxs[0]; last = idxs[-1]
        Q = s['Q'].get(tidx)
        if Q:                                   # 3.4: cut window from the trial's own parameters (also probe / blackout-only)
            m0 = next((i for i in idxs if sl[i]['state'] == 4), None)
            if m0 is None: continue
            cut = m0 + Q['phase']; cut_end = min(cut + max(Q['cutlen'], 1) - 1, last)
            if Q['gapms'] and Q['kept'] != 255:   # the frozen gap starts at the first tour boundary at or after the cut phase
                gcut = m0 + ((Q['phase'] + 7) // 8) * 8
                if Q['cutlen'] == 0: cut = gcut; cut_end = min(gcut, last)
            if Q['kept'] == 255: cond = 0
        else:
            cut = next((i for i in idxs if sl[i]['iv'] == 'S'), None)
            if cond == 0: cut = next((i for i in idxs if sl[i]['state'] == 4), None)   # pseudo-cut at the first measured slot
            if cut is None: continue
            cut_end = max((i for i in idxs if sl[i]['iv'] == 'S'), default=None)
            if cond == 0: cut_end = cut + 504 - 1
            cut_end = min(cut_end, last)
        pre = sl[max(0, cut - 128):cut]
        a0 = anchor_of(pre)
        last_rep = next((cut - i for i in range(cut - 1, max(-1, cut - 1024), -1) if sl[i]['rep']), None)
        during = sl[cut:cut_end + 1]
        if Q and cond: kept = asc[Q['kept']] if (asc and Q['kept'] < 4) else None   # 8 = nothing kept (blackout)
        else: kept = a0 if cond == 0 else (asc[cond - 1] if asc else None)   # control: the anchor itself, nothing cut
        opp = [k for k, x in enumerate(during) if x['iv'] != 'S' and x['tx'] and (kept is None or x['tx'] == kept)]
        # first reply from the cut instant on any channel, in microseconds (spans frozen gaps and the resume)
        fr_any = next((i for i in range(cut, last + 1) if sl[i]['rep']), None)
        t_ref = (sl[cut - 1]['t'] + 3970) if cut > 0 else sl[cut]['t']   # when the cut slot would have started (before any frozen gap)
        first_any_us = (sl[fr_any]['t'] - t_ref) if fr_any is not None else None
        first_opp = opp[0] if opp else None
        firstrep = next((k for k, x in enumerate(during) if x['rep'] and (cond or x['tx'] == kept)), None)
        missed = sum(1 for k in opp if firstrep is None or k < firstrep)
        rep_ch = collections.Counter(x['tx'] for x in during if x['rep'])
        # longest outage within the cut, counted from the cut instant
        lo = 0; run = 0
        for x in during:
            run = 0 if x['rep'] else run + 1; lo = max(lo, run)
        after = sl[cut_end + 1:last + 1]
        res_first = next((k for k, x in enumerate(after) if x['rep']), None)
        stable = None
        for k in range(0, max(0, len(after) - 32), 8):
            if all(any(y['rep'] for y in after[k + 8 * j:k + 8 * j + 8]) for j in range(4)): stable = k; break
        a1 = anchor_of(after[-256:]) if after else None
        rel = (asc.index(kept) - asc.index(a0)) % 4 if (asc and kept in asc and a0 in asc) else None
        # reception quality of the kept channel once it is answered: replies / transmissions after the first reply
        after_first = [x for k, x in enumerate(during) if firstrep is not None and k > firstrep and x['iv'] != 'S' and x['tx'] == kept]
        q = (sum(x['rep'] for x in after_first) / len(after_first)) if after_first else None
        anom_pre = [sl[i]['dev'] for i in range(max(first, cut - 256), cut) if abs(sl[i]['dev']) > 50]
        anom_meas = [sl[i]['dev'] for i in range(cut, last + 1) if abs(sl[i]['dev']) > 50]
        last_anom = max((i for i in range(first, cut) if abs(sl[i]['dev']) > 50), default=None)
        reps_after_anom = sum(1 for i in range(last_anom + 1, cut) if sl[i]['rep']) if last_anom is not None else None
        pre_rate = sum(x['rep'] for x in pre if x['tx'] == a0) / max(1, sum(1 for x in pre if x['tx'] == a0)) if a0 else None
        rows.append(dict(session=sidx, round=int(T[6]), comp=s['comp'],
            q_kept=Q['kept'] if Q else None, q_cutlen=Q['cutlen'] if Q else None, q_phase=Q['phase'] if Q else None,
            q_probe=Q['probe'] if Q else None, q_gapms=Q['gapms'] if Q else None,
            first_reply_any_us=first_any_us, first_reply_any_channel=sl[fr_any]['tx'] if fr_any is not None else None,
            timing_anomalies_meas=len(anom_meas), timing_anomaly_pre_slots_before_cut=(cut - last_anom) if last_anom is not None else None,
            max_anomaly_us=max([abs(v) for v in anom_pre + anom_meas], default=0), anchor_replies_after_anomaly=reps_after_anom,
            pre_cut_anchor_rate=round(pre_rate, 3) if pre_rate is not None else None,
            ident=s['id2'], ident_full=s['full'], tx_row=(s.get('row') or {}).get('tx'), row_derived=(s.get('row') or {}).get('derived'), row_override=(s.get('row') or {}).get('override'), order={0: 'ASC', 2: 'TABLE', 5: 'DESC'}.get(s['order'], s['order']), tx_order='-'.join(map(str, order or [])),
            trial=tidx, cond=cond, kept=kept, init_anchor=a0,
            kept_pos_after_anchor_tx=pos_after(order, a0, kept) if kept and cond else None,
            slots_since_last_reply=last_rep, opportunities=len(opp), missed_before_first_reply=missed,
            first_reply_slots=firstrep, first_opportunity_slots=first_opp, cut_phase=cut % 8,
            excess_slots=(firstrep - first_opp) if (firstrep is not None and first_opp is not None) else None,
            excess_ms=round((firstrep - first_opp) * SLOT_MS, 1) if (firstrep is not None and first_opp is not None) else None,
            rel_freq={0: 'anchor', 1: 'higher', 2: 'opposite', 3: 'lower'}.get(rel), wraps=(rel in (1, 3) and abs(asc.index(kept) - asc.index(a0)) == 3) if rel is not None else None,
            kept_quality=round(q, 3) if q is not None else None, first_reply_ms=round(firstrep * SLOT_MS, 1) if firstrep is not None else None,
            first_reply_channel=during[firstrep]['tx'] if firstrep is not None else None,
            replies_in_cut=sum(rep_ch.values()), reply_channels_in_cut='/'.join(f'{c}:{n}' for c, n in sorted(rep_ch.items())),
            longest_outage_slots=lo, resume_first_reply_slots=res_first, resume_stable_slots=stable, result_anchor=a1,
            moved=(a1 is not None and a0 is not None and a1 != a0),
            move_pos_tx=pos_after(order, a0, a1), move_pos_asc=pos_after(asc, a0, a1), move_pos_desc=pos_after(desc, a0, a1),
            firmware_migration=int(T[29]) if len(T) > 29 and T[29].isdigit() else None))
    return rows


def summarize(rows, out=print):
    if not rows: out('no retain-one sessions'); return
    out('NOTE: exploratory; trial is the unit. Control = condition 0 (nothing cut), pseudo-cut at the same instant.')
    groups = collections.defaultdict(list)
    for r in rows: groups[(r['ident_full'] or r['ident'], r['order'])].append(r)   # never merge identities sharing id2
    for (ident, order), rs in sorted(groups.items()):
        ctl = [r for r in rs if r['cond'] == 0]
        cl = [r['missed_before_first_reply'] for r in ctl if r['first_reply_slots'] is not None]
        thr = max([3] + cl)          # at least 4 unanswered chances (2 tours) and above every control trial
        out(f'\n== identity {ident}, transmitted order {order} ({rs[0]["tx_order"]}); control: unanswered anchor chances before '
            f'the first reply {sorted(cl)} -> interruption = more than {thr} unanswered chances on the kept channel, or no reply')
        out('  kept  pos-after-anchor(tx)  n  interrupted  first-reply ms (median, range)  missed opp (median)  anchor moved  move pos tx/asc/desc')
        sub = collections.defaultdict(list)
        for r in rs:
            if r['cond']: sub[(r['kept'], r['kept_pos_after_anchor_tx'])].append(r)
        for (kept, pos), g in sorted(sub.items(), key=lambda k: (k[0][1] if k[0][1] is not None else 9, k[0][0])):
            fr = [r['first_reply_ms'] for r in g if r['first_reply_ms'] is not None]
            intr = sum(1 for r in g if r['first_reply_slots'] is None or r['missed_before_first_reply'] > thr)
            mv = [r for r in g if r['moved']]
            out(f'  {str(kept):>4}  {str(pos):>20}  {len(g):>2}  {intr:>4}/{len(g):<6} '
                f'{(statistics.median(fr) if fr else float("nan")):>8.1f} ({min(fr) if fr else "-"}..{max(fr) if fr else "-"})  '
                f'{statistics.median([r["missed_before_first_reply"] for r in g]):>10}  {len(mv):>4}/{len(g):<4} '
                f'{[(r["move_pos_tx"], r["move_pos_asc"], r["move_pos_desc"]) for r in mv]}')
    out('\nReading (Pascal): with the receiver\'s own order there should be no interruption whichever channel is kept;'
        '\nwith a wrong order, interruptions for some kept channels. A short delay for every non-anchor channel regardless'
        '\nof order points to "locks onto the first available transmission"; no interruption in any order points to a'
        '\nreceiver that follows the transmitted order. Control interruption (surfaces) is not observable from telemetry.')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('log'); ap.add_argument('--csv')
    ap.add_argument('--full-ident', action='store_true', help="3.4.1: 'ident' column = full identity id0id1id2 (e.g. 080292); default keeps id2 for older scripts")
    a = ap.parse_args()
    rows = [r for i, s in enumerate(load(a.log)) for r in analyze_session(s, i)]
    if a.full_ident:
        for r in rows:
            if r['ident_full'] and '?' not in r['ident_full']: r['ident'] = r['ident_full'].replace(' ', '')
    summarize(rows)
    if a.csv and rows:
        w = csv.DictWriter(open(a.csv, 'w', newline=''), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == '__main__':
    main()
