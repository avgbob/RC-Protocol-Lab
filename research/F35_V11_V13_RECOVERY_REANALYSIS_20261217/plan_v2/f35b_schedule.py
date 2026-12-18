#!/usr/bin/env python3
"""Deterministic Stage 2 request schedule (HOPDIAG 3.4.1, identity 08 00 92, mode S comp 2, TMAP 8 8 8 8, frozen gaps).
Unit of randomisation = session (order and gap can change only at session boundaries: C_ORDER and SR are refused while
busy). Block = 3 sessions at one gap: T (TABLE = V11 traversal), A (ASC = V13 traversal), N (ASC again = negative
control, identical RF to A). Labels A and N are randomised within each block; the RF configuration of A and N is
identical, so the firmware cannot distinguish them. Each session = rounds x (1 no-cut control + 1 blackout), the two
conditions permuted per round by the firmware (seeded, logged in C records). Nothing here is queued or sent."""
import csv, json, random, os, sys, argparse
SEED = 0xB2C0DE
LABEL_ORDER = {'T': 'TABLE', 'A': 'ASC', 'N': 'ASC'}
ORDER_ARG = {'TABLE': 2, 'ASC': 0}

def build(gaps=(8, 40, 96, 164), reps=2, rounds=2, seed=SEED):
    rng = random.Random(seed)
    blocks = [g for g in gaps for _ in range(reps)]
    rng.shuffle(blocks)
    out = []; s = 0
    for b, g in enumerate(blocks):
        labs = ['T', 'A', 'N']; rng.shuffle(labs)
        for lab in labs:
            s += 1
            out.append(dict(session=s, block=b + 1, gap=g, label=lab, order=LABEL_ORDER[lab], order_arg=ORDER_ARG[LABEL_ORDER[lab]],
                            rounds=rounds, controls=rounds, blackouts=rounds))
    return out

def requests(sched, req_id='S2_blackout_clock_v2'):
    pre = dict(id=req_id + '_0_prelude', commands=[
        'say STAGE 2 PRELUDE. Motors PHYSICALLY DISCONNECTED, radio throttle at minimum. The window will ask for the aircraft power cycle and YES (proven HOPDIAG bind).',
        'ping', 'status', 'bindid 92', 'status',
        'set mode LIVE', 'set ident 92', 'set comp 1', 'start', 'wait 20', 'stop', 'set comp 0', 'status',
        'say Prelude done. Claude checks the LIVE replies before Stage 2 runs. Do not touch anything.'])
    cmds = ['say STAGE 2 MAIN: %d sessions, about %d min. Do not touch the radio or the aircraft.' % (len(sched), round(len(sched) * 26.0 / 60)),
            'tmap 8 8 8 8']
    gap = None
    for x in sched:
        if x['gap'] != gap: cmds.append('sr 0 0 0 %d' % x['gap']); gap = x['gap']
        cmds.append('runcfg 2 mode=S ident=92 comp=2 order=%d rounds=%d' % (x['order_arg'], x['rounds']))
    cmds += ['tmap 9 9 9 9', 'sr 504 0 0 0', 'status', 'say Stage 2 done. Claude analyses before anything else.']
    return pre, dict(id=req_id + '_1_main', commands=cmds)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default='.'); ap.add_argument('--rounds', type=int, default=2)
    ap.add_argument('--reps', type=int, default=2); a = ap.parse_args()
    sched = build(rounds=a.rounds, reps=a.reps)
    with open(os.path.join(a.out, 'schedule_stage2.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(sched[0])); w.writeheader(); w.writerows(sched)
    pre, main = requests(sched)
    for r in (pre, main):
        with open(os.path.join(a.out, 'DRAFT_NOT_QUEUED_' + r['id'] + '.json'), 'w') as f: json.dump(r, f, indent=1)
    from collections import Counter
    c = Counter((x['label'], x['gap']) for x in sched)
    print('sessions', len(sched), 'blocks', max(x['block'] for x in sched))
    for lab in 'TAN':
        print(lab, 'sessions', sum(1 for x in sched if x['label'] == lab), 'blackouts', sum(x['blackouts'] for x in sched if x['label'] == lab),
              'controls', sum(x['controls'] for x in sched if x['label'] == lab), 'by gap', {g: c[(lab, g)] for g in sorted({x['gap'] for x in sched})})
