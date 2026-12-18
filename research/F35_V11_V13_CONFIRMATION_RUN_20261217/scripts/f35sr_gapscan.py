#!/usr/bin/env python3
"""Per-trial reconstruction of HOPDIAG3.4 experiment-4 interruptions straight from W/T/D/B records (no reliance on the
trial's validity flag; the firmware reason code is reported alongside).

  f35sr_gapscan.py RAWLOG [--after ISO-TIME] [--csv OUT]

For every retain trial with an interruption (frozen gap, all-channel suppression, or a probe cut) it reports: full bound
identity (B record), pre-interruption anchor (most replies in the 16 tours before), last reply before, interruption
start/end (us), the transmitter's sequence counter across it, every transmission opportunity after it (slot, channel,
code), and the first reply (channel, time from the end of the interruption, its index among opportunities)."""
import argparse, collections, csv

SLOT = 3970


def recs(path, after):
    for ln in open(path, errors='replace'):
        ln = ln.rstrip('\n')
        p = [''] + [ln] if (len(ln) > 1 and ln[1] == ',') else ln.split(' ', 1)     # simulator logs carry no timestamp
        if len(p) < 2 or (after and p[0] and p[0] < after): continue
        yield p[0], p[1].rsplit('*', 1)[0].split(',')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('raw'); ap.add_argument('--after'); ap.add_argument('--csv')
    a = ap.parse_args()
    bound = None; sess = None; S = collections.defaultdict(lambda: dict(W=[], T={}, D={}, full=None)); LW = {}
    for ts, f in recs(a.raw, a.after):
        if f[0] == 'B' and len(f) > 7 and f[6] == 'ack': bound = f'{f[4]} {f[8] if len(f) > 8 else "??"} {f[5]}'
        elif f[0] == 'C': sess = int(f[2]); S[sess]['full'] = bound
        elif sess is None: continue
        elif f[0] == 'W' and len(f) > 20: S[sess]['W'].append(f)
        elif f[0] == 'T': S[sess]['T'][int(f[2])] = f
        elif f[0] == 'D': S[sess]['D'][int(f[2])] = f
        elif f[0] == 'L' and len(f) > 8: LW[f[2]] = f      # 3.4.1 first post-gap transmission, keyed by its tour
    rows = []
    for s, d in sorted(S.items()):
        W = d['W']
        bytrial = collections.defaultdict(list)
        for f in W: bytrial[int(f[3])].append(f)
        for idx, Dr in sorted(d['D'].items()):
            kept = int(Dr[6]); cutlen = int(Dr[7]); probe = int(Dr[9]); gap = int(Dr[10]); cond = int(Dr[4])
            if kept == 255: continue
            tours = [f for f in bytrial.get(idx, []) if f[4] in ('3', '4')]      # settle + measure (trial index = trial in progress)
            meas = [f for f in tours if f[4] == '4']
            if not meas: continue
            pre = [f for f in tours if f[4] == '3'][-16:]
            cnt = collections.Counter()
            last_rep = None
            for f in pre:
                tx = f[11].split('/')
                for p, c in enumerate(f[14]):
                    if c in 'es': cnt[int(tx[p])] += 1; last_rep = int(f[10]) + p * SLOT
            anchor = cnt.most_common(1)[0][0] if cnt else None
            # interruption: frozen gap = time jump at the first measure tour; otherwise suppressed slots ('S') then resume
            m0 = meas[0]; prev = pre[-1] if pre else None
            jump = int(m0[10]) - int(prev[10]) - 8 * SLOT if prev else 0
            seq_step = (int(m0[9]) - int(prev[9])) % 120 if prev else None
            slots = []
            for f in meas:
                tx = f[11].split('/'); iv = f[13]; code = f[14]; t0 = int(f[10])
                for p in range(8): slots.append(dict(t=t0 + p * SLOT, tx=int(tx[p]), iv=iv[p], code=code[p], seq=int(f[9]) + p))
            if gap:
                t_end = int(m0[10]); t_start = t_end - gap * 1000; start_i = 0
            else:
                i = 0
                while i < len(slots) and slots[i]['iv'] == 'S': i += 1
                t_start = slots[0]['t']; t_end = slots[i]['t'] if i < len(slots) else None; start_i = i
                if probe: t_end = t_start; start_i = 0            # probe cut: the interruption is the whole cut window
            opp = []; first = None
            for j, sl in enumerate(slots[start_i:]):
                if sl['iv'] in ('S',) or sl['tx'] == 0: continue
                opp.append(sl)
                if sl['code'] in 'es' and first is None: first = (sl, len(opp) - 1)
            T = d['T'].get(idx)
            lw = LW.get(m0[2]) if gap else None
            rows.append(dict(session=s, ident_full=d['full'], trial=idx, cond=cond, kept=kept, cutlen=cutlen, probe=probe, gapms=gap,
                             reason=int(T[26]) if T else None, txto=int(T[24]) if T else None,
                             anchor=anchor, last_reply_before_end_us=(t_end - last_rep) if (last_rep and t_end) else None,
                             time_jump_us=jump, seq_step_across=seq_step,
                             post_codes=''.join(sl['code'] for sl in slots[start_i:start_i + 16]),
                             post_tx='/'.join(str(sl['tx']) for sl in slots[start_i:start_i + 8]),
                             first_reply_ch=first[0]['tx'] if first else None,
                             first_reply_after_end_us=(first[0]['t'] - t_end) if (first and t_end) else None,
                             first_reply_opp_index=first[1] if first else None,
                             resume_code=m0[14][0] if gap else None,
                             L_gap_us=lw[3] if lw else None, L_wake_lead_us=lw[4] if lw else None, L_resume_dev_us=lw[5] if lw else None,
                             L_tx_complete=lw[7] if lw else None, L_tx_us=lw[8] if lw else None))
    keys = list(rows[0]) if rows else []
    if a.csv:
        w = csv.DictWriter(open(a.csv, 'w', newline=''), fieldnames=keys); w.writeheader(); w.writerows(rows)
    for r in rows: print(r)


if __name__ == '__main__':
    main()
