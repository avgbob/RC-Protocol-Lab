#!/usr/bin/env python3
"""Rebuild every HOPDIAG 3.3 / 3.4 retain-one (mode S, comp 1) trial slot by slot from the raw USB logs.

Reads the raw `.log` files (host timestamp + firmware line); uses only W (per-tour), C (session), S (state), T (trial),
D (3.4 retain-one), O (scheduler anomaly), M (migration) and I (identity) records. Checksums are verified.

Output: one row per trial with the anchor before the cut, the kept channel, the receiver recovery step of the kept
channel, its TX position, the exact slot-level timeline (last anchor TX, last anchor reply, cut start, every kept
opportunity and whether it was answered), and a per-slot JSON timeline for re-analysis.

usage: parse_ro.py OUT_DIR LOG [LOG ...]
"""
import csv, json, os, re, sys
from collections import Counter, defaultdict

SLOT_US = 3970
ID_TAB = {0: None, 1: (0x08, 0x00, 0x92), 2: (0x08, 0x00, 0xB1), 3: (0x08, 0x00, 0x8E), 4: (0x08, 0x00, 0x94),
          5: (0x08, 0x00, 0x95), 6: (0x08, 0x00, 0x91), 7: (0x08, 0x00, 0x97), 8: (0x08, 0x00, 0x93),
          9: (0x08, 0x00, 0x8F), 10: (0x08, 0x00, 0x90), 11: (0x08, 0x00, 0x96)}
OWN = (0x2F, 0x00, 0x3D)                       # module's own identity on Dec 17 (HOPDIAG bench records)
HOP = [[0x0C, 0x2A, 0x1B, 0x39], [0x0F, 0x2D, 0x1E, 0x3D], [0x12, 0x31, 0x21, 0x41], [0x15, 0x34, 0x24, 0x44], [0x18, 0x37, 0x27, 0x47]]
V13_ORD = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]]   # table-index orders by selector sum & 3
ORD_NAME = {0: 'ASC', 2: 'TABLE', 5: 'DESC', 4: 'REV'}
LINE = re.compile(r'^(\S+) ([A-Z]),(.*)\*([0-9A-F]{2})\s*$')


def ok_ck(body):
    x = 0
    for ch in body:
        x ^= ord(ch)
    return x


def receiver_cycle(idb):
    """Receiver recovery cycle (channels) = the V13 / factory traversal of the identity (final findings sec. 10-11)."""
    s = (idb[0] + idb[1] + idb[2]) & 0xFF
    row = HOP[s % 5]
    return [row[i] for i in V13_ORD[s & 3]], s % 5, s & 3


def parse(path):
    tours = []                    # dicts per W line
    events = []                   # (kind, fields, line_no)
    bad = 0
    cust = None
    with open(path, 'r', errors='replace') as f:
        for ln, line in enumerate(f):
            m = LINE.match(line)
            if not m:
                continue
            ts, typ, body, ck = m.groups()
            if ok_ck(f'{typ},{body}') != int(ck, 16):
                bad += 1
                continue
            v = body.split(',')
            if typ == 'W':
                (seq, tour, trial, state, ident, order, rot, timing, seq0, t0, tx, rx, it, code, rpid, lat, cont, cpid, dev, tdev) = v[:20]
                tours.append(dict(tour=int(tour), trial=int(trial), state=int(state), ident=int(ident), order=int(order),
                                  rot=int(rot), t0=int(t0), tx=[int(c) for c in tx.split('/')], rx=[int(c) for c in rx.split('/')],
                                  it=it, code=code, rpid=rpid, cpid=cpid, dev=[int(d) for d in dev.split('/')], ts=ts, ln=ln))
            elif typ == 'I' and v[2] == 'ident3':
                cust = cust or []
                cust.append((ln, (int(v[3], 16), int(v[4], 16), int(v[5], 16))))
                events.append(('I', v, ln, ts))
            else:
                events.append((typ, v, ln, ts))
    return tours, events, bad, cust


def build_trials(path, tag):
    tours, events, bad, cust = parse(path)
    # sessions from C lines, in line order; map each W to its session by line number
    sess = []
    for typ, v, ln, ts in events:
        if typ == 'C':
            c = [x for (l, x) in (cust or []) if l < ln]
            sess.append(dict(ln=ln, session=int(v[1]), mode=int(v[2]), ident=int(v[3]), order=int(v[4]), comp=int(v[7]), plan=v[11],
                             meas=int(v[13]), cust=c[-1] if c else None, D={}))
    for typ, v, ln, ts in events:
        if typ == 'D':
            i = max(k for k, x in enumerate(sess) if x['ln'] < ln)
            sess[i]['D'][int(v[1])] = dict(comp=int(v[2]), cond=int(v[3]), arank=int(v[4]), kept=int(v[5]), cutlen=int(v[6]),
                                           phase=int(v[7]), probe=int(v[8]), gapms=int(v[9]))
    ovr = []
    for typ, v, ln, ts in events:
        if typ == 'O':
            ovr.append((ln, int(v[1]), int(v[2])))
    sess_lns = [s['ln'] for s in sess]
    import bisect
    def session_of(ln):
        i = bisect.bisect_right(sess_lns, ln) - 1
        return sess[i] if i >= 0 else None
    # flatten slots
    slots = []
    for t in tours:
        s = session_of(t['ln'])
        for p in range(8):
            slots.append(dict(abs=t['tour'] * 8 + p, tour=t['tour'], pos=p, trial=t['trial'], state=t['state'], ident=t['ident'],
                              order=t['order'], tx=t['tx'][p], rx=t['rx'][p], it=t['it'][p], code=t['code'][p], rpid=t['rpid'][p],
                              t_us=t['t0'] + p * SLOT_US + 0, ln=t['ln'], sess=s))
    # index by abs slot (tour numbers are monotonic within a log, but restarts reset them: keep list order)
    trials = []
    i = 0
    n = len(slots)
    while i < n:
        sl = slots[i]
        s = sl['sess']
        if not (s and s['mode'] == 9 and s['comp'] == 1 and sl['state'] == 4 and sl['it'] == 'S'):
            i += 1
            continue
        # cut starts at the first suppressed slot of this MEAS block; walk back to the start of the block (MEAS start)
        j = i
        while j > 0 and slots[j - 1]['state'] == 4 and slots[j - 1]['trial'] == sl['trial'] and slots[j - 1]['sess'] is s:
            j -= 1
        cut0 = j                     # cut phase is 0 in every retain-one session: the cut starts at the first MEAS slot
        dl = s['D'].get(sl['trial'])
        if dl and (dl['phase'] != 0):
            raise SystemExit(f'unexpected cut phase {dl}')
        # cut end: last suppressed slot of this block
        k = i
        while k + 1 < n and slots[k + 1]['state'] == 4 and slots[k + 1]['trial'] == sl['trial'] and slots[k + 1]['sess'] is s:
            k += 1
        block_end = k
        cut_slots = [x for x in range(cut0, block_end + 1)]
        supp_idx = [x for x in cut_slots if slots[x]['it'] == 'S']
        cut_end = supp_idx[-1]
        kept_ch = Counter(slots[x]['tx'] for x in range(cut0, cut_end + 1) if slots[x]['it'] != 'S' and slots[x]['tx']).most_common(1)
        kept = kept_ch[0][0] if kept_ch else None
        # pre-cut window: the 64 slots before the cut (SETTLE / MEAS of the same trial, normal transmission)
        pre = [x for x in range(max(0, cut0 - 256), cut0) if slots[x]['sess'] is s]
        rep = Counter(slots[x]['tx'] for x in pre[-128:] if slots[x]['code'] in 'es')
        anchor = rep.most_common(1)[0][0] if rep else None
        idb = ID_TAB.get(sl['ident']) if sl['ident'] not in (0, 13) else (OWN if sl['ident'] == 0 else s['cust'])
        cyc, row, sel = receiver_cycle(idb)
        txo = [slots[cut0 - 8 + 2 * q]['tx'] if slots[cut0 - 8 + 2 * q]['tx'] else None for q in range(4)]   # TX order of the last pre-cut tour
        rec = dict(log=tag, session=s['session'], ident=f'{idb[0]:02X} {idb[1]:02X} {idb[2]:02X}', row=row, selector=sel,
                   order=ORD_NAME.get(s['order'], s['order']), trial=sl['trial'], tx_order='-'.join(map(str, txo)),
                   rx_cycle='-'.join(map(str, cyc)), anchor=anchor, kept=kept, cut_start_abs=slots[cut0]['abs'],
                   cut_start_pos=slots[cut0]['pos'], cut_len=cut_end - cut0 + 1, meas_slots=s['meas'],
                   probe=(dl or {}).get('probe', 0), gapms=(dl or {}).get('gapms', 0), d_cutlen=(dl or {}).get('cutlen', ''),
                   d_kept_rank=(dl or {}).get('kept', ''), d_cond=(dl or {}).get('cond', ''))
        if anchor is None or kept is None or anchor not in cyc or kept not in cyc or None in txo:
            rec['status'] = 'unusable (no anchor / kept / tx order)'
            trials.append(rec)
            i = block_end + 1
            continue
        rec['rx_step'] = (cyc.index(kept) - cyc.index(anchor)) % 4
        rec['tx_pos'] = (txo.index(kept) - txo.index(anchor)) % 4
        rec['anchor_txidx'] = txo.index(anchor)
        rec['kept_txidx'] = txo.index(kept)
        t_cut = slots[cut0]['t_us']
        # last anchor TX slot and last anchor reply before the cut
        la_tx = max(x for x in pre if slots[x]['tx'] == anchor)
        la_rep = [x for x in pre if slots[x]['tx'] == anchor and slots[x]['code'] in 'es']
        la_rep = max(la_rep) if la_rep else None
        rec['last_anchor_tx_ms'] = round((slots[la_tx]['t_us'] - t_cut) / 1000, 3)
        rec['last_anchor_reply_ms'] = round((slots[la_rep]['t_us'] - t_cut) / 1000, 3) if la_rep is not None else ''
        rec['last_anchor_reply_is_last_tx'] = la_rep == la_tx
        # replies in the two anchor slots of the last pre-cut dwell
        a2 = [x for x in pre[-8:] if slots[x]['tx'] == anchor]
        rec['last_dwell_replies'] = ''.join('1' if slots[x]['code'] in 'es' else '0' for x in a2)
        rec['last_reply_rpid'] = slots[la_rep]['rpid'] if la_rep is not None else ''
        rec['last_reply_code'] = slots[la_rep]['code'] if la_rep is not None else ''
        # kept opportunities during the cut
        opp = [x for x in range(cut0, cut_end + 1) if slots[x]['tx'] == kept and slots[x]['it'] != 'S']
        first = next((x for x in opp if slots[x]['code'] in 'es'), None)
        rec['n_opps'] = len(opp)
        rec['first_opp_ms'] = round((slots[opp[0]]['t_us'] - t_cut) / 1000, 3) if opp else ''
        rec['first_reply_ms'] = round((slots[first]['t_us'] - t_cut) / 1000, 3) if first is not None else ''
        rec['missed_before_first'] = opp.index(first) if first is not None else len(opp)
        rec['replies_in_cut'] = sum(1 for x in opp if slots[x]['code'] in 'es')
        rec['kept_quality'] = round(rec['replies_in_cut'] / len(opp), 4) if opp else ''
        rec['first_reply_pos_in_dwell'] = (slots[first]['pos'] & 1) if first is not None else ''
        rec['first_reply_code'] = slots[first]['code'] if first is not None else ''
        rec['first_reply_rpid'] = slots[first]['rpid'] if first is not None else ''
        # opportunity timeline relative to last anchor reply and last anchor TX (ms), with outcome
        ref_r = slots[la_rep]['t_us'] if la_rep is not None else None
        ref_t = slots[la_tx]['t_us']
        nkeep = (opp.index(first) + 10) if first is not None else len(opp)      # every opportunity up to the first reply, plus 10
        rec['opps'] = json.dumps([[round((slots[x]['t_us'] - t_cut) / 1000, 2), 1 if slots[x]['code'] in 'es' else 0] for x in opp[:nkeep]])
        # replies heard on suppressed slots (should be none) and replies on other channels
        rec['replies_suppressed_slots'] = sum(1 for x in range(cut0, cut_end + 1) if slots[x]['it'] == 'S' and slots[x]['code'] == 'R')
        # scheduler anomalies inside [cut - 64 slots, first reply]
        lo = slots[max(0, cut0 - 64)]['ln']; hi = slots[first if first is not None else cut_end]['ln']
        rec['overruns_near_cut'] = sum(1 for (ln, a, d) in ovr if lo <= ln <= hi)
        # pre-cut anchor quality (last 128 slots on the anchor)
        pa = [x for x in pre[-128:] if slots[x]['tx'] == anchor]
        rec['pre_anchor_rate'] = round(sum(1 for x in pa if slots[x]['code'] in 'es') / len(pa), 4) if pa else ''
        # longest run of unanswered anchor opportunities in the pre-cut 256 slots
        run = best = 0
        for x in [x for x in pre if slots[x]['tx'] == anchor]:
            if slots[x]['code'] in 'es':
                run = 0
            else:
                run += 1; best = max(best, run)
        rec['pre_max_miss_run'] = best
        rec['status'] = 'ok' if anchor != kept else 'anchor kept'
        trials.append(rec)
        i = block_end + 1
    return trials, bad, slots


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    allr = []
    for p in sys.argv[2:]:
        tag = os.path.basename(p)
        tr, bad, _ = build_trials(p, tag)
        print(f'{tag}: {len(tr)} retain-one cuts, {bad} lines with bad checksum')
        allr += tr
    keys = []
    for r in allr:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(os.path.join(out, 'retain_one_trials_rebuilt.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(allr)


if __name__ == '__main__':
    main()
