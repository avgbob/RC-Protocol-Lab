#!/usr/bin/env python3
"""Spontaneous (natural) link events in normal four-channel transmission, from the raw HOPDIAG logs.

Every tour with all 8 slots transmitted normally ('n') is used, in any mode and state, outside retain-one cuts and
probes. Records:
  * reply-to-reply gaps on the anchor (outages; written as a histogram per log, mode, identity and order), and
  * anchor migrations: consecutive replies on different channels, with the receiver-cycle step from the old to the
    new channel, the TX position of the new channel after the old one, and the delay from the old channel's last
    reply (and from its last transmitted packet before the new reply) to the first reply on the new channel.

usage: natural.py OUT_DIR LOG [LOG ...]
"""
import csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_ro import parse, receiver_cycle, ID_TAB, OWN, ORD_NAME
import bisect

SLOT = 3.97


def main():
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    mig = []; gaps = []
    for path in sys.argv[2:]:
        tag = os.path.basename(path)
        tours, events, bad, cust = parse(path)
        sess = [(ln, int(v[1]), int(v[2]), int(v[7])) for typ, v, ln, ts in events if typ == 'C']
        custs = sorted(cust or [])
        sl = [s[0] for s in sess]
        prev = None          # (tag, abs slot, channel, tour index) of the previous reply
        last_tx = {}         # channel -> abs slot of its latest transmission
        seg = 0
        prev_tour = None
        for t in tours:
            # segment breaks: tour discontinuity or any non-normal slot
            normal = t['it'] == 'nnnnnnnn' and all(c for c in t['tx']) and t['tx'] == t['rx']
            cont = prev_tour is not None and t['tour'] == prev_tour + 1
            if not normal or not cont:
                seg += 1; prev = None; last_tx = {}
            prev_tour = t['tour']
            if not normal:
                continue
            i = bisect.bisect_right(sl, t['ln']) - 1
            mode = sess[i][2] if i >= 0 else -1
            cu = [x for (l, x) in custs if l < t['ln']]
            idb = ID_TAB.get(t['ident']) if t['ident'] not in (0, 13) else (OWN if t['ident'] == 0 else (cu[-1] if cu else None))
            if idb is None:
                continue
            cyc, row, sel = receiver_cycle(idb)
            txo = [t['tx'][2 * q] for q in range(4)]
            for p in range(8):
                a = t['tour'] * 8 + p
                ch = t['tx'][p]
                if t['code'][p] in 'es':
                    if prev and prev[0] == seg:
                        g = a - prev[1]
                        if prev[2] == ch:
                            gaps.append(dict(log=tag, mode=mode, ident=f'{idb[0]:02X} {idb[1]:02X} {idb[2]:02X}', order=ORD_NAME.get(t['order'], t['order']),
                                             channel=ch, gap_slots=g, state=t['state']))
                        else:
                            old = prev[2]
                            if old in cyc and ch in cyc and old in txo:
                                # the old channel's last transmission before this reply
                                lt = last_tx.get(old)
                                mig.append(dict(log=tag, mode=mode, state=t['state'], ident=f'{idb[0]:02X} {idb[1]:02X} {idb[2]:02X}', selector=sel,
                                                order=ORD_NAME.get(t['order'], t['order']), old=old, new=ch,
                                                rx_step=(cyc.index(ch) - cyc.index(old)) % 4, tx_pos=(txo.index(ch) - txo.index(old)) % 4,
                                                slots_since_old_reply=g, slots_since_old_last_tx=(a - lt) if lt is not None else '',
                                                new_pos_in_dwell=p & 1))
                    prev = (seg, a, ch)
                last_tx[ch] = a
    agg = {}
    for g in gaps:
        k = (g['log'], g['mode'], g['ident'], g['order'], g['gap_slots'])
        agg[k] = agg.get(k, 0) + 1
    gaps = [dict(log=k[0], mode=k[1], ident=k[2], order=k[3], gap_slots=k[4], count=v) for k, v in sorted(agg.items())]
    for name, rows in (('natural_migrations.csv', mig), ('natural_anchor_gap_histogram.csv', gaps)):
        if rows:
            with open(os.path.join(out, name), 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(f'{len(mig)} migrations, {sum(g["count"] for g in gaps)} anchor reply gaps')


if __name__ == '__main__':
    main()
