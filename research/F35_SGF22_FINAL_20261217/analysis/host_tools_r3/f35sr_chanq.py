#!/usr/bin/env python3
"""Kept-channel reply rate decomposed by channel, frequency rank, transmitted slot position, first/second packet of the
dwell pair, and payload sequence state, from raw W records of retain-one cut windows (all retain modes, any log).

  f35sr_chanq.py RAWLOG [RAWLOG ...] --csv OUT

Unit: one kept-channel transmission window inside a cut after the receiver's first reply on the kept channel in that
trial ('locked' windows). Rows: ident_full, session, trial, channel, rank, slot pos, pair half, seq mod 8, cpid, replied."""
import argparse, collections, csv, os


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('raw', nargs='+'); ap.add_argument('--csv', required=True)
    a = ap.parse_args(); out = []
    for path in a.raw:
        bound = None; sess = None; full = None; tag = os.path.basename(path)
        cur = {}                               # (sess, trial) -> locked?
        for ln in open(path, errors='replace'):
            p = ln.rstrip('\n').split(' ', 1)
            if len(p) < 2: continue
            f = p[1].rsplit('*', 1)[0].split(',')
            if f[0] == 'B' and len(f) > 7 and f[6] == 'ack': bound = f'{f[4]} {f[8] if len(f) > 8 else "00"} {f[5]}'
            elif f[0] == 'C': sess = int(f[2]); full = bound
            elif f[0] == 'W' and len(f) > 20 and f[4] == '4' and 'S' in f[13]:
                tx = [int(x) for x in f[11].split('/')]; row = sorted(set(int(x) for x in f[12].split('/')))
                key = (tag, sess, int(f[3]))
                for pos in range(8):
                    if f[13][pos] != 'n' or tx[pos] == 0: continue
                    rep = f[14][pos] in 'es'
                    if rep and key not in cur: cur[key] = True
                    if key in cur:
                        out.append(dict(log=tag, ident_full=full, session=sess, trial=int(f[3]), ch=tx[pos],
                                        rank=row.index(tx[pos]) if tx[pos] in row else -1, pos=pos, half=pos & 1,
                                        seq8=(int(f[9]) + pos) % 8, cpid=f[18][pos], replied=int(rep)))
    w = csv.DictWriter(open(a.csv, 'w', newline=''), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print(len(out), 'locked kept-channel windows')


if __name__ == '__main__':
    main()
