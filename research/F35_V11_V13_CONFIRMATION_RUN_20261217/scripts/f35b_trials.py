#!/usr/bin/env python3
"""Stage 2 trial table from the proven per-trial reconstruction (host_r3/f35sr_gapscan.py --csv), the raw log and the
bridge result of the main request.
  f35b_trials.py GAPSCAN.csv RAWLOG RESULT.json schedule_stage2.csv [--utc-offset-h -5] [--out trials_stage2.csv]
            [--sessions-out sessions_stage2.csv]

Session mapping (time-based, so a skipped or refused session cannot shift the labels of later ones):
  * the k-th `runcfg` command of the bridge result is schedule session k; its wall-clock window is reconstructed from the
    result's start time and the per-command durations (local time; converted with --utc-offset-h);
  * every firmware C record (session start) in the raw log is assigned to the runcfg window containing it (window start - 0.5 s to window end);
    a window must contain at most one C record, and every C record must fall in a window, else the script stops;
  * the C record's order field must equal the scheduled traversal (ASC 0, TABLE 2), and the logged post-gap TX order
    (post_tx) and gapms of every trial must equal the schedule, else the script stops (no silent relabelling).
Session status (written to --sessions-out):
  * NO_START  - the runcfg window holds no C record (START refused or not reached);
  * ACQ_SKIP  - C record present, the firmware skipped the identity after 3 failed acquisitions (A ... skip) or paused;
  * RUN       - C record present and trials reconstructed.
  NO_START and ACQ_SKIP sessions contribute no trials. They are NOT re-run. The analysis then drops every block that
  lacks one of the two labels of a contrast (f35b_analysis._perms) and declares the contrast INCONCLUSIVE_BLOCKS_LOST
  below 6 complete blocks, exactly as PREREG_S2 section 3 states.
Trial validity (as E2, f35sr_e2.py): firmware reason 0 and L record tx_complete = 1. A valid trial without any reply in
the measurement block is kept as CENSORED (k empty), not dropped."""
import csv, sys, json, argparse, collections, datetime
POST = {'ASC': '24/24/39/39/55/55/71/71', 'TABLE': '24/24/55/55/39/39/71/71'}
ORDER_ARG = {'ASC': 0, 'TABLE': 2}
SLOT_US = 3970

def ts(s):
    return datetime.datetime.fromisoformat(s)

def runcfg_windows(result, utc_offset_h):
    d = json.load(open(result)); t = ts(d['started']) - datetime.timedelta(hours=utc_offset_h); w = []
    for c in d['commands']:
        t1 = t + datetime.timedelta(seconds=c['seconds'])
        if c['cmd'].startswith('runcfg'): w.append((t, t1, c['cmd']))
        t = t1
    return w

def log_events(raw):
    C = []; skips = []
    for ln in open(raw, errors='replace'):
        p = ln.rstrip('\n').split(' ', 1)
        if len(p) < 2: continue
        f = p[1].rsplit('*', 1)[0].split(',')
        if f[0] == 'C': C.append((ts(p[0]), int(f[2]), int(f[5])))          # time, firmware session, order
        elif f[0] == 'A' and len(f) >= 4 and f[-1] in ('skip', 'pause'): skips.append(ts(p[0]))
    return C, skips

def load(gapscan, raw, result, schedule, utc_offset_h=-5):
    sch = list(csv.DictReader(open(schedule)))
    win = runcfg_windows(result, utc_offset_h)
    if len(win) != len(sch): sys.exit(f'STOP: result has {len(win)} runcfg commands, schedule has {len(sch)}')
    C, skips = log_events(raw)
    tol = datetime.timedelta(seconds=0.5); fw2s = {}; status = {}
    for i, (t0, t1, cmd) in enumerate(win):
        s = sch[i]
        if f"order={s['order_arg']}" not in cmd: sys.exit(f'STOP: runcfg {i + 1} is "{cmd}", schedule says order {s["order_arg"]}')
        inside = [c for c in C if t0 - tol <= c[0] < t1]      # C follows START ~0.3 s after the window opens
        if len(inside) > 1: sys.exit(f'STOP: runcfg window {i + 1} holds {len(inside)} C records')
        if not inside: status[int(s['session'])] = 'NO_START'; continue
        t, fws, order = inside[0]
        if order != int(s['order_arg']): sys.exit(f'STOP: firmware session {fws} order {order}, schedule says {s["order_arg"]}')
        fw2s[str(fws)] = s
        status[int(s['session'])] = 'ACQ_SKIP' if any(t0 - tol <= k < t1 for k in skips) else 'RUN'
    stray = [c for c in C if win and win[0][0] - tol <= c[0] < win[-1][1] and str(c[1]) not in fw2s]
    if stray: sys.exit(f'STOP: C records outside every runcfg window: {stray}')
    out = []; excl = collections.Counter()
    for r in csv.DictReader(open(gapscan)):
        if r['cond'] != '1' or r['session'] not in fw2s: continue
        s = fw2s[r['session']]
        if r['post_tx'] != POST[s['order']]: sys.exit(f"STOP: firmware session {r['session']} sent {r['post_tx']}, schedule says {s['order']}")
        if int(r['gapms']) != int(s['gap']): sys.exit(f"STOP: firmware session {r['session']} gap {r['gapms']} ms, schedule says {s['gap']}")
        if r['reason'] != '0': excl['firmware reason ' + r['reason']] += 1; continue
        if r['L_tx_complete'] != '1': excl['no L tx_complete=1'] += 1; continue
        if not r['anchor']: excl['no pre-interruption anchor'] += 1; continue
        k = round(int(r['first_reply_after_end_us']) / SLOT_US) if r['first_reply_ch'] else None
        out.append(dict(session=int(s['session']), block=int(s['block']), label=s['label'], order=s['order'], gap=int(s['gap']),
                        anchor=int(r['anchor']), k=k, first_reply_ch=r['first_reply_ch'], fw_session=r['session'], trial=r['trial']))
    for sess, st in status.items():
        if st == 'RUN' and not any(t['session'] == sess for t in out): status[sess] = 'RUN_NO_VALID_TRIALS'
    return out, excl, sch, status

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('gapscan'); ap.add_argument('raw'); ap.add_argument('result'); ap.add_argument('schedule')
    ap.add_argument('--utc-offset-h', type=float, default=-5); ap.add_argument('--out', default='trials_stage2.csv')
    ap.add_argument('--sessions-out', default='sessions_stage2.csv')
    a = ap.parse_args(); tr, excl, sch, status = load(a.gapscan, a.raw, a.result, a.schedule, a.utc_offset_h)
    with open(a.out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['session', 'block', 'label', 'order', 'gap', 'anchor', 'k', 'first_reply_ch', 'fw_session', 'trial'])
        w.writeheader(); w.writerows(tr)
    with open(a.sessions_out, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['session', 'block', 'label', 'gap', 'status', 'valid_blackouts'])
        for s in sch:
            n = int(s['session']); w.writerow([n, s['block'], s['label'], s['gap'], status[n], sum(1 for t in tr if t['session'] == n)])
    print('valid blackout trials', len(tr), 'excluded', dict(excl), 'censored', sum(1 for t in tr if t['k'] is None))
    print('session status', collections.Counter(status.values()))
    print('per label', dict(collections.Counter(t['label'] for t in tr)), 'scheduled per label', dict(collections.Counter(s['label'] for s in sch for _ in range(int(s['blackouts'])))))
