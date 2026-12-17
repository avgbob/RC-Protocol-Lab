#!/usr/bin/env python3
"""Independent offline analysis of an F35 hop-order diagnostic log (LOG_FORMAT.md).

Written separately from the firmware: nothing here is generated from or shares code with F35_hopdiag_core.h.
  1. integrity: line checksums, sequence gaps, overlong lines, recorder drops (H lines)
  2. reconstruction: every trial is recomputed from the per-slot window records (W lines) and compared with the
     firmware's own trial summary (T lines): anchor, anchor-normalised success, window and reply counts per position
  3. statistics: paired contrasts are rebuilt from the trial table and re-tested (exact sign-flip for n <= 14, Monte
     Carlo otherwise; t intervals) and compared with the firmware's R lines; mode verdicts (A/B parts, S, X, M) are
     re-derived from the raw data with the pre-registered rules and compared with the V lines
  4. exports: trials.csv, windows.csv, probes.csv, cells.csv, contrasts.csv, verdicts.csv, report.txt
Measurements describe the RECEIVER's response. Better telemetry does not identify the factory traversal.
A missing reply is never evidence that a control packet was not accepted: the receiver may act without answering.
Handles hopdiag 3 and 3.1 logs (3.1: frequency-matched X controls, isolated Mode M variant).
usage: f35hd_analyze.py LOGFILE [LOGFILE ...] [--out DIR] [--no-windows]
  several logs (e.g. a continuous and an isolated Mode M session) are analysed together and compared
"""
import argparse, csv, itertools, math, os, random, sys
from collections import Counter, defaultdict

STATE = {0: 'IDLE', 1: 'BIND', 2: 'ACQ', 3: 'SETTLE', 4: 'MEAS', 5: 'GAP', 6: 'SCORE', 7: 'PAUSE', 8: 'DONE', 9: 'LIVE',
         10: 'TAG', 11: 'RQSET', 12: 'RQMEAS', 13: 'MREC', 14: 'MARM', 15: 'MPOST'}
MODE = {0: 'LIVE', 1: 'A', 2: 'B', 3: 'C', 4: 'D', 5: 'E', 6: 'T', 7: 'F', 8: 'X', 9: 'S', 10: 'M', 11: 'P'}
ACT = {0: 'unknown', 1: 'not activated', 2: 'activated (operator)', 3: 'INIT done, unconfirmed'}
PAYC = {0: 'constant neutral', 1: 'constant non-neutral (ele +40)', 2: 'elevator alternating on all channels',
        3: 'alternating on the anchor only', 4: 'alternating on non-anchor channels only'}
IDB = {0: 'own', 1: '92', 2: 'B1', 3: '8E', 4: '94', 5: '95', 6: '91', 7: '97', 8: '93', 9: '8F', 10: '90', 11: '96'}
IDSUM = {1: 0x9A, 2: 0xB9, 3: 0x96, 4: 0x9C, 5: 0x9D, 6: 0x99, 7: 0x9F, 8: 0x9B, 9: 0x97, 10: 0x98, 11: 0x9E}
REASON = ['ok', 'OVR', 'TXTO', 'OBS', 'SHARE', 'ABORT', 'MIGR']
T_FIELDS = ('idx ident kind cond round pass attempt order rot timing ch0 anchor succ lock phchg outage gaps4 pidx pideval lat '
            'chg ovr txto resid reason migr ref_anchor win nE nS nbad supp xt xr xw xrep xbad xoa_w xoa_rep sw srep mode xsup '
            'pay act0 act1 stick_chg ele_chg thr_max hubf').split()
W_FIELDS = 'tour trial state ident order rot timing seq0 t0 tx rx ints codes pids lats cont cpid dev tdev'.split()
P_FIELDS = ('tour ident ctx k cr pch anchor rpos ppos sched attempt len pid lat cont pre post mig valid order iso').split()
DELTA, MINP = 30, 6


def xor_ok(line):
    s = line.rfind('*')
    if s < 0: return False
    x = 0
    for ch in line[:s]: x ^= ord(ch)
    return line[s + 1:s + 3].upper() == f'{x:02X}'


def parse(paths):
    sess, cur = [], None
    stats = Counter()
    for path in paths:
        last = None; cur = None
        for raw in open(path, errors='replace'):
            sess, cur, last = parse_line(raw, path, sess, cur, stats, last)
    return sess, stats


def parse_line(raw, path, sess, cur, stats, last):
    if True:
        line = raw.strip()
        if ' ' in line and line[:4].isdigit():            # .raw format: "<timestamp> <line>"
            line = line.split(' ', 1)[1]
        if not line or line[0] == '>': return sess, cur, last
        stats['lines'] += 1
        if not xor_ok(line): stats['bad_checksum'] += 1; return sess, cur, last
        body = line[:line.rfind('*')]
        f = body.split(',')
        try: seq = int(f[1])
        except (ValueError, IndexError): stats['unparsed'] += 1; return sess, cur, last
        if last is not None and seq != (last + 1) % 65536:
            stats['seq_gaps'] += 1; stats['lines_missing'] += (seq - last - 1) % 65536
            if cur is not None: cur['gaps'] += 1
        last = seq
        t, a = f[0], f[2:]
        if t == 'X': stats['overlong'] += 1; return sess, cur, last
        if t == 'H':
            stats['last_drops'] = int(a[5]); stats['ovr_total'] = int(a[6]); stats['txto_total'] = int(a[7]); stats['version'] = a[1]
            return sess, cur, last
        def new(cfg):
            return dict(cfg=cfg, src=path, gaps=0, T=[], W=[], P=[], R=[], V=[], Q=[], O=[], A=[], B=[], M=[], K=[], G=[], Y=[], other=[])
        if t == 'C':
            cur = new(dict(zip('session mode ident order timing rounds comp passes gap seed plan settle meas ovr_us minpairs delta'.split(), a)))
            sess.append(cur); return sess, cur, last
        if cur is None:
            cur = new({}); sess.append(cur)
        if t == 'T':
            d = {k: (v if k in ('win', 'nE', 'nS', 'nbad') else int(v)) for k, v in zip(T_FIELDS, a)}
            d['layout31'] = 'xsup' in d; d.setdefault('xsup', 0)
            for k in ('pay', 'act0', 'act1', 'stick_chg', 'ele_chg', 'thr_max', 'hubf'): d.setdefault(k, -1)
            cur['T'].append(d)
        elif t == 'W': cur['W'].append(dict(zip(W_FIELDS, a)))
        elif t == 'U': cur.setdefault('U', {})[int(a[0])] = a
        elif t == 'I': cur.setdefault('I', []).append(a)
        elif t == 'P': cur['P'].append(a)
        elif t in cur: cur[t].append(a)
        else: cur['other'].append((t, a))
    return sess, cur, last


# ------------------------------------------------------------------------------------------------ reconstruction
def rebuild_trials(s):
    """Recompute each steady/reacq trial from its measured tours (W lines in MEAS/RQMEAS with the trial's index)."""
    by = defaultdict(list)
    for w in s['W']:
        st = int(w['state'])
        if st in (4, 12): by[int(w['trial'])].append(w)
    out = {}
    for idx, ws in by.items():
        win, rep, win_p = Counter(), Counter(), [[0, 0, 0, 0] for _ in range(8)]
        for w in ws:
            rx = w['rx'].split('/'); ints, codes = w['ints'], w['codes']
            for p in range(8):
                if ints[p] != 'n' or codes[p] in ('t', '?', '-'): continue
                ch = int(rx[p]); win[ch] += 1; win_p[p][0] += 1
                if codes[p] in 'es': rep[ch] += 1; win_p[p][1 if codes[p] == 'e' else 2] += 1
                elif codes[p] == 'x': win_p[p][3] += 1
        if not win: continue
        anc = max(rep, key=lambda c: (rep[c], -c)) if rep else min(win)
        out[idx] = dict(tours=len(ws), anchor=anc, succ=(1000 * rep[anc] // win[anc]) if win[anc] else 0, win_p=win_p)
    return out


def check_trials(s, rec):
    mism = []
    for t in s['T']:
        r = rec.get(t['idx'])
        if r is None: mism.append((t['idx'], 'no window records')); continue
        fw = [int(x) for x in t['win'].split('/')]
        if r['anchor'] != t['anchor']: mism.append((t['idx'], f"anchor {r['anchor']} != {t['anchor']}"))
        elif r['succ'] != t['succ']: mism.append((t['idx'], f"succ {r['succ']} != {t['succ']}"))
        elif [x[0] for x in r['win_p']] != fw: mism.append((t['idx'], f"windows {[x[0] for x in r['win_p']]} != {fw}"))
    return mism


# ------------------------------------------------------------------------------------------------ statistics
TQ975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110,
         2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]
TQ950 = [6.314, 2.920, 2.353, 2.132, 2.015, 1.943, 1.895, 1.860, 1.833, 1.812, 1.796, 1.782, 1.771, 1.761, 1.753, 1.746, 1.740,
         1.734, 1.729, 1.725, 1.721, 1.717, 1.714, 1.711, 1.708, 1.706, 1.703, 1.701, 1.699, 1.697]


def signflip(d, one_sided=False, draws=200000, seed=1):
    n = len(d)
    if n == 0: return 1.0
    obs = sum(d) if one_sided else abs(sum(d))
    if n <= 14:
        c = 0
        for m in range(1 << n):
            s = sum(-v if (m >> i) & 1 else v for i, v in enumerate(d))
            c += (s if one_sided else abs(s)) >= obs
        return c / (1 << n)
    rng = random.Random(seed); c = 0
    for _ in range(draws):
        s = sum(v if rng.random() < 0.5 else -v for v in d)
        c += (s if one_sided else abs(s)) >= obs
    return (c + 1) / (draws + 1)


def summary(d):
    n = len(d)
    if n < 2: return dict(n=n, mean=(d[0] if d else 0), ci95=None, ci90=None)
    m = sum(d) / n; sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)); se = sd / math.sqrt(n)
    q = lambda tab, inf: tab[n - 2] if n - 1 <= 30 else inf
    return dict(n=n, mean=m, ci95=q(TQ975, 1.96) * se, ci90=q(TQ950, 1.645) * se)


def classify(d, p):
    if len(d) < MINP: return 'invalid'
    sm = summary(d)
    if p < 0.05: return 'SIG+' if sm['mean'] > 0 else 'SIG-'
    if abs(sm['mean']) + sm['ci90'] < DELTA: return 'EQUIV'
    return 'inconcl'


def pairs_for(mode, K):
    if mode in (1, 2): return [(0, 1), (0, 2), (1, 2)]
    if mode == 7: return [(0, 5), (0, 2), (5, 2)] + list(itertools.combinations(range(6), 2))
    if mode == 9: return [(3, 2), (1, 0), (2, 0), (3, 0)]
    if mode == 4: return [(1, 0)]
    return list(itertools.combinations(range(K), 2))


def paired(trials, ident, a, b):
    best = {}
    for t in trials:
        if t['ident'] != ident or t['kind'] != 0 or t['cond'] > 5: continue
        key = (t['round'] + 16 * t['pass'], t['cond'])
        if key not in best or (best[key]['reason'] and not t['reason']) or not t['reason']: best[key] = t
    d = []
    for rp in sorted(set(k[0] for k in best)):
        x, y = best.get((rp, a)), best.get((rp, b))
        if x and y and not x['reason'] and not y['reason'] and x['anchor'] == y['anchor']: d.append(x['succ'] - y['succ'])
    return d


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [None] * len(ps); stop = False
    for r, i in enumerate(order):
        sig = not stop and ps[i] * (len(ps) - r) < 0.05
        if not sig: stop = True
        adj[i] = sig
    return adj


def wilson_up(k, n, z=1.645):
    if not n: return 1.0
    p = k / n; d = 1 + z * z / n
    return (p + z * z / (2 * n) + z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d


def z2p(k1, n1, k2, n2):
    if not n1 or not n2: return 0.0
    p = (k1 + k2) / (n1 + n2)
    if p <= 0 or p >= 1: return 0.0
    return (k1 / n1 - k2 / n2) / math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))


# ------------------------------------------------------------------------------------------------ verdicts (independent)
def verdict_parts(mode, con):
    """con[ident] = list of contrasts, first = primary (asc-desc for A/B/F)."""
    out = {}
    def prim(i): return con.get(i, [None])[0]
    if mode in (1, 7):
        a, b = prim(1), prim(2)
        if not a or not b or a['class'] == 'invalid' or b['class'] == 'invalid': out['A'] = 'INVALID'
        else:
            comb = a['d'] + [-x for x in b['d']]
            p1 = signflip(comb, True); p2 = signflip(a['d'] + b['d']); sm = summary(comb)
            if p1 < 0.05 and a['mean'] > 0 and b['mean'] < 0 and a['class'] != 'SIG-' and b['class'] != 'SIG+': out['A'] = 'VALIDATED'
            elif p2 < 0.05: out['A'] = 'GENERIC'
            elif abs(sm['mean']) + sm['ci90'] < DELTA and all(c['class'] not in ('SIG+', 'SIG-') for c in (a, b)): out['A'] = 'NOT VALIDATED: EQUIVALENT'
            else: out['A'] = 'NOT VALIDATED: INCONCLUSIVE'
    if mode in (2, 7):
        comb, gen, valid, agA, agB, sig = [], [], 0, 0, 0, 0
        for i in range(3, 8):
            c = prim(i)
            if not c or not c['d']: continue
            sgn = -1 if IDSUM[i] & 1 else 1
            comb += [sgn * x for x in c['d']]; gen += c['d']
            if c['class'] == 'invalid': continue
            valid += 1
            if c['mean'] != 0:
                if (c['mean'] > 0) == (sgn > 0): agA += 1
                else: agB += 1
            sig += c['class'] in ('SIG+', 'SIG-')
        if valid < 3: out['B'] = 'INVALID'
        else:
            p1, p2, sm = signflip(comb), signflip(gen), summary(comb)
            if p1 < 0.05 and sm['mean'] > 0 and agA >= 3 and agA * 4 >= valid * 3: out['B'] = 'FAVOURS PARITY'
            elif p1 < 0.05 and sm['mean'] < 0 and agB >= 3 and agB * 4 >= valid * 3: out['B'] = 'FAVOURS ROW'
            elif abs(sm['mean']) + sm['ci90'] < DELTA and (not sig or p2 < 0.05): out['B'] = 'NEITHER'
            else: out['B'] = 'INCONCLUSIVE'
    if mode == 9:
        refs = prim(1) and prim(2) and prim(1)['d'] and prim(2)['d']
        ds = {i: c[0]['d'] for i, c in con.items() if c and c[0]['d']}
        comb = sum(([(-x if (refs and i == 2) else x) for x in d] for i, d in ds.items()), [])
        gen = sum(ds.values(), [])
        p1, p2, sm = signflip(comb), signflip(gen), summary(comb)
        valid = sum(1 for c in con.values() if c and c[0]['class'] != 'invalid')
        ma, mb = (prim(1) or {}).get('mean', 0), (prim(2) or {}).get('mean', 0)
        if not valid: out['S'] = 'INVALID'
        elif refs and p1 < 0.05 and ma * mb < 0: out['S'] = 'IDENTITY-DEPENDENT (flips with factory direction)'
        elif p2 < 0.05 and (not refs or ma * mb > 0): out['S'] = 'GENERIC'
        elif sm['ci90'] is not None and abs(sm['mean']) + sm['ci90'] < DELTA: out['S'] = 'EQUIVALENT (+-3 pp)'
        else: out['S'] = 'INCONCLUSIVE'
    return out


def verdict_M(probes):
    acc = defaultdict(lambda: [0, 0, 0, 0])            # ident -> nA, hA, nB, hB
    for p in probes:
        if p['valid'] != 1: continue
        a = acc[p['ident']]
        hit = p['len'] in (0, 1)
        if p['cr'] == 1: a[0] += 1; a[1] += hit
        elif p['cr'] == 3: a[2] += 1; a[3] += hit
    ids = sorted(acc)
    if not ids: return 'INVALID', {}
    zs = {i: z2p(acc[i][1], acc[i][0], acc[i][3], acc[i][2]) for i in ids}
    few = any(min(acc[i][0], acc[i][2]) < 20 for i in ids)
    nosig = all(wilson_up(acc[i][1] + acc[i][3], acc[i][0] + acc[i][2]) < 0.03 for i in ids)
    if 1 in acc and 2 in acc:
        Z, G = (zs[1] - zs[2]) / math.sqrt(2), (zs[1] + zs[2]) / math.sqrt(2)
        if few: v = 'INVALID'
        elif Z > 1.645 and zs[1] > 0 and zs[2] < 0: v = 'MATCHES FACTORY DIRECTION'
        elif Z < -1.645 and zs[1] < 0 and zs[2] > 0: v = 'CONTRADICTS FACTORY DIRECTION'
        elif abs(G) > 1.96: v = 'SAME DIRECTION FOR BOTH (generic)'
        elif nosig: v = 'NO NEIGHBOUR REPLIES'
        else: v = 'INCONCLUSIVE'
    else:
        z = zs[ids[0]]
        v = 'INVALID' if few else 'ASC NEIGHBOUR' if z > 1.96 else 'DESC NEIGHBOUR' if z < -1.96 else 'NO NEIGHBOUR REPLIES' if nosig else 'INCONCLUSIVE'
    return v, {IDB.get(i, i): dict(nA=acc[i][0], hA=acc[i][1], nB=acc[i][2], hB=acc[i][3], z=round(zs[i], 2)) for i in ids}


def verdict_X(trials):
    """hopdiag 3: controls 16..19 = (tx rank t suppressed, rx anchor). hopdiag 3.1: control 16+c matches cell c exactly
    (same transmit slot, same receive frequency, TX suppressed)."""
    cells = defaultdict(lambda: [0, 0]); anc = defaultdict(lambda: [0, 0])
    l31 = any(t.get('layout31') for t in trials)
    for t in trials:
        if t['kind'] or t['reason']: continue
        c = cells[(t['ident'], t['cond'])]; c[0] += t['xw']; c[1] += t['xrep']
        a = anc[t['ident']]; a[0] += t['xoa_w']; a[1] += t['xoa_rep']
    out = {}
    for ident in sorted(set(i for i, _ in cells)):
        resp, invalid, none = False, False, True; flagged = []
        for c in range(32 if l31 else 20):
            n, k = cells[(ident, c)]
            if n < 20: invalid = True; continue
            if c == 0 or c >= 16: continue
            tr, rr = c >> 2, c & 3
            cn, ck = cells[(ident, 16 + c)] if l31 else cells[(ident, 16 + tr)]
            if k >= 3 and z2p(k, n, ck, cn) > 2.71:
                resp = True
                # explicit alternative: the receiver's ordinary reply on the TX channel heard while listening on rr
                own_n, own_k = cells[(ident, tr * 4 + tr)]
                ratio = (k / n) / (own_k / own_n) if own_n and own_k else None
                flagged.append(f't{tr}>r{rr} {k}/{n} vs control {ck}/{cn}' + (
                    f'; same-slot reply on the TX channel {own_k}/{own_n} (ratio {ratio:.3f}): cross-channel reception of that reply is an alternative explanation'
                    if tr != rr and own_k else '; no reply on the TX channel itself in that slot'))
            if wilson_up(k, n) >= 0.02: none = False
        n0, k0 = cells[(ident, 0)]; no, ko = anc[ident]
        retune = None
        if n0 >= 20 and no >= 20:
            p0, po = k0 / n0, ko / no; se = math.sqrt(p0 * (1 - p0) / n0 + po * (1 - po) / no + 1e-12)
            retune = ('non-inferior (at most 10 pp worse)' if l31 else 'equivalent (+-5 pp)') if (p0 - po - 1.645 * se > -0.10 if l31 else abs(p0 - po) + 1.645 * se < 0.05) \
                else 'DEFICIT' if p0 - po + 1.96 * se < 0 else 'undetermined'
        out[IDB.get(ident, ident)] = dict(verdict='RESPONSIVE' if resp else 'INVALID' if invalid else 'NONE' if none else 'INCONCLUSIVE',
                                          retune=retune, anchor_retune=f'{k0}/{n0}', anchor_normal=f'{ko}/{no}',
                                          controls='frequency-matched (3.1)' if l31 else 'anchor-only (3)', responsive_cells=flagged)
    return out, cells, l31


def pid_profile(s):
    """Reply-PID steps between consecutive replies on the same channel within a trial, by resident windows between them.
    The 2-bit PID cannot distinguish k from k+4 accepted packets: only small gaps (nR <= 2) are interpretable."""
    prof = defaultdict(Counter)
    lastp = {}
    for w in s['W']:
        if int(w['state']) not in (4, 12): continue
        tr = int(w['trial']); rx = w['rx'].split('/')
        for p in range(8):
            if w['ints'][p] != 'n' or w['codes'][p] in ('t', '-'): continue
            ch = int(rx[p]); key = (tr, ch)
            cnt = lastp.get(key, (None, -1))
            if w['codes'][p] in 'es':
                pid = int(w['pids'][p])
                if cnt[0] is not None: prof[min(cnt[1], 4)][(pid - cnt[0]) % 4] += 1
                lastp[key] = (pid, 0)
            elif cnt[0] is not None: lastp[key] = (cnt[0], cnt[1] + 1)
    return prof


def fisher(a, b, c, d):
    """two-sided Fisher exact p for [[a, b], [c, d]]"""
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    tot = math.comb(n, c1)
    def pr(x): return math.comb(r1, x) * math.comb(r2, c1 - x) / tot
    po = pr(a)
    return min(1.0, sum(pr(x) for x in range(max(0, c1 - r2), min(r1, c1) + 1) if pr(x) <= po * (1 + 1e-9)))


def rebuild_M(s, P):
    """Check every mode M probe against the per-slot records: the probe window (channel, reply class), the arming reply
    k slots earlier on the anchor, and the intervening windows (normal traffic, or suppressed in the isolated variant)."""
    win = []
    for w in s['W']:
        rx = w['rx'].split('/')
        for p in range(8): win.append((w['ints'][p], w['codes'][p], int(rx[p])))
    probes = [i for i, x in enumerate(win) if x[0] == 'P']
    if len(probes) != len(P): return 0, [f'{len(probes)} probe windows in the slot records vs {len(P)} probe lines']
    bad = []
    for i, p in zip(probes, P):
        ints, code, rx = win[i]
        cls = {'e': 0, 's': 1, 'x': 2, '.': -1, 't': -2}.get(code, 9)
        if rx != p['pch'] or cls != p['len']: bad.append((p['tour'], f'probe window {code}@{rx} vs len {p["len"]}@{p["pch"]}')); continue
        k = p['k']; arm = win[i - k] if i - k >= 0 else None
        if not arm or arm[0] != 'n' or arm[1] not in 'es' or arm[2] != p['anchor']:
            bad.append((p['tour'], f'arming window {arm}')); continue
        mid = [win[j][0] for j in range(i - k + 1, i)]
        want = 'S' if p['iso'] else 'n'
        if any(x != want for x in mid): bad.append((p['tour'], f'intervening windows {"".join(mid)} (expected all {want})'))
    return len(P) - len(bad), bad


def payload_P(s, T, say):
    """verify the transmitted payload of every measured tour against its mode P condition, and check the confounders"""
    U = s.get('U', {})
    tours = defaultdict(list)
    for w in s['W']:
        if int(w['state']) == 4: tours[int(w['trial'])].append(w)
    bad, checked = [], 0
    for t in T:
        if t['kind'] or t['pay'] < 0 or t['pay'] > 4: continue
        for w in tours.get(t['idx'], []):
            u = U.get(int(w['tour']))
            if not u: bad.append((t['idx'], 'no payload record')); break
            slots = u[1].split('/'); tx = w['tx'].split('/'); checked += 1
            for p in range(8):
                b = bytes.fromhex(slots[p]); ch = int(tx[p])
                thr, rud, ele, ail = b[0], b[1], b[2], b[3]
                anc = ch == t['ref_anchor']
                vary = t['pay'] == 2 or (t['pay'] == 3 and anc) or (t['pay'] == 4 and not anc)
                ok = thr == 0 and rud == 128 and ail == 128 and (
                    ele == 168 if t['pay'] == 1 else ele in (88, 168) if vary else ele == 128)
                if not ok: bad.append((t['idx'], f'tour {w["tour"]} slot {p}: {slots[p]}')); break
    say(f'  payload verification: {checked} measured tours checked, ' + ('all match their condition (throttle 0, aileron/rudder neutral, elevator as specified)'
        if not bad else f'MISMATCHES {bad[:4]}'))
    by = defaultdict(list)
    for t in T:
        if not t['kind'] and 0 <= t['pay'] <= 4: by[t['pay']].append(t)
    ids = set(t['ident'] for t in T)
    say(f'  identity/RF address constant across conditions: {"yes" if len(ids) == 1 else "NO " + str(ids)}')
    for c in sorted(by):
        L = by[c]; v = [t for t in L if not t['reason']]
        mean = lambda k, X: sum(x[k] for x in X) / len(X) if X else float('nan')
        say(f'  cond {c} {PAYC[c]}: {len(v)}/{len(L)} valid, anchor success {mean("succ", v) / 10:.1f} %, overruns {sum(t["ovr"] for t in L)}, '
            f'max SEND deviation {max((t["resid"] for t in L), default=0)} us, hub frames/trial {mean("hubf", L):.0f}, migrations {sum(t["migr"] for t in L)}, '
            f'radio stick activity in {sum(1 for t in L if t["stick_chg"] > 0)} trials, activation at start {dict(Counter(ACT[t["act0"]] for t in L))}')
    return not bad


def interpret_P(con, say):
    """which property of the payload does the telemetry follow? (pre-registered reading of the four contrasts vs neutral)"""
    for ident, lst in con.items():
        sig = {(c['a'], c['b']): c for c in lst if c['class'] in ('SIG+', 'SIG-')}
        g = lambda a: (0, a) in sig or (a, 0) in sig
        content, allchg, anchg, nonchg = g(1), g(2), g(3), g(4)
        if not (content or allchg or anchg or nonchg):
            say(f'  {IDB.get(ident)}: no payload condition differs from constant neutral after Holm (absence is not proof of no effect)')
            continue
        parts = []
        if content: parts.append('a constant non-neutral payload changes telemetry (content)')
        if anchg: parts.append('changes on the anchor packets change telemetry')
        if nonchg: parts.append('changes on NON-anchor packets change telemetry: the receiver processes packets it does not answer')
        if allchg and not (anchg or nonchg): parts.append('only changes on all channels together change telemetry')
        say(f'  {IDB.get(ident)}: ' + '; '.join(parts))


def compare_M(groups, say):
    """isolated vs continuous Mode M sessions, per identity: offset 1 (no intervening slot in either variant) must agree
    statistically; offsets 2..8 show what the intervening transmissions change."""
    if not (groups.get(0) and groups.get(1)):
        return
    say('\n=== Mode M: isolated (intervening slots suppressed) vs continuous traffic ===')
    for ident in sorted(set(p['ident'] for g in groups.values() for p in g)):
        G = {v: [p for p in groups[v] if p['ident'] == ident] for v in (0, 1)}
        if not G[0] or not G[1]: continue
        def cnt(v, pred):
            sel = [p for p in G[v] if pred(p)]; return sum(p['len'] in (0, 1) for p in sel), len(sel)
        # offset 1 consistency, per context and rank, Holm-adjusted
        cells, ps = [], []
        for ctx in (0, 1):
            for cr in range(4):
                h0, n0 = cnt(0, lambda p: p['k'] == 1 and p['ctx'] == ctx and p['cr'] == cr)
                h1, n1 = cnt(1, lambda p: p['k'] == 1 and p['ctx'] == ctx and p['cr'] == cr)
                if n0 and n1: cells.append((ctx, cr, h0, n0, h1, n1)); ps.append(fisher(h0, n0 - h0, h1, n1 - h1))
        adj = holm(ps)
        diff = [f'ctx{c[0]} rank{c[1]} {c[2]}/{c[3]} vs {c[4]}/{c[5]} p={p:.3g}' for c, p, a in zip(cells, ps, adj) if a]
        say(f'  {IDB.get(ident)} offset 1 (identical stimulus in both variants), {len(cells)} cells, Fisher + Holm: ' +
            ('no significant difference (consistent; not a proof of identity)' if not diff else 'SIGNIFICANT DIFFERENCES ' + '; '.join(diff) +
             ' -> sessions differ for reasons other than isolation (drift, receiver state, bench); interpret offsets 2..8 with care'))
        # offsets 1..8: replies at the neighbours (ranks 1..3), isolated minus continuous
        ps, rows = [], []
        for k in range(1, 9):
            h0, n0 = cnt(0, lambda p: p['k'] == k and p['cr'] != 0); h1, n1 = cnt(1, lambda p: p['k'] == k and p['cr'] != 0)
            if not n0 or not n1: continue
            ps.append(fisher(h0, n0 - h0, h1, n1 - h1)); rows.append((k, h0, n0, h1, n1))
        adj = holm(ps)
        for (k, h0, n0, h1, n1), p, a in zip(rows, ps, adj):
            p0, p1 = h0 / n0, h1 / n1; se = math.sqrt(p0 * (1 - p0) / n0 + p1 * (1 - p1) / n1)
            say(f'    k={k}: neighbour replies continuous {h0}/{n0} isolated {h1}/{n1}  diff {100 * (p1 - p0):+.1f} pp '
                f'(95% CI {100 * (p1 - p0 - 1.96 * se):+.1f}..{100 * (p1 - p0 + 1.96 * se):+.1f}) p={p:.3g}{" significant (Holm)" if a else ""}')
    say('  Missing replies in either variant do not show that the probe was not accepted.')


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('log', nargs='+'); ap.add_argument('--out', default=None); ap.add_argument('--no-windows', action='store_true')
    a = ap.parse_args()
    out = a.out or os.path.splitext(a.log[0])[0] + '_analysis'
    os.makedirs(out, exist_ok=True)
    sess, st = parse(a.log)
    recon = []                    # per session: (status, detail)
    mgroups = defaultdict(list)
    rep = open(os.path.join(out, 'report.txt'), 'w')
    def say(*x):
        msg = ' '.join(str(v) for v in x); print(msg); rep.write(msg + '\n')
    say(f'log {", ".join(a.log)} (firmware {st.get("version", "?")}): {st["lines"]} lines, {st["bad_checksum"]} checksum errors, {st["seq_gaps"]} sequence gaps '
        f'({st["lines_missing"]} lines missing), {st["overlong"]} overlong, recorder drops {st.get("last_drops", 0)}, '
        f'scheduler overruns {st.get("ovr_total", "?")}, TX timeouts {st.get("txto_total", "?")}')
    say('NOTE: results describe the receiver\'s responses; better telemetry does not identify the factory traversal.')
    say('NOTE: a missing reply is not evidence that a control packet was not accepted; replies heard off the TX channel may be '
        'cross-channel reception of an ordinary reply (leakage, aliasing) rather than a receiver response.')
    ok_all = st['bad_checksum'] == 0
    wt = csv.writer(open(os.path.join(out, 'trials.csv'), 'w', newline='')); wt.writerow(['session'] + T_FIELDS)
    wp = csv.writer(open(os.path.join(out, 'probes.csv'), 'w', newline='')); wp.writerow(['session'] + P_FIELDS)
    wc = csv.writer(open(os.path.join(out, 'contrasts.csv'), 'w', newline=''))
    wc.writerow('session ident a b n mean ci95 ci90 p class fw_n fw_mean fw_p fw_class match'.split())
    wv = csv.writer(open(os.path.join(out, 'verdicts.csv'), 'w', newline='')); wv.writerow('session part analyzer firmware'.split())
    ww = None if a.no_windows else csv.writer(open(os.path.join(out, 'windows.csv'), 'w', newline=''))
    if ww: ww.writerow('session tour trial state ident pos tx rx intervention code reply_pid latbin content ctl_pid dev_us seq'.split())
    FWV = {1: 'A VALIDATED', 2: 'A GENERIC', 3: 'A NOT VALIDATED: EQUIVALENT', 4: 'A NOT VALIDATED: INCONCLUSIVE', 5: 'A INVALID',
           6: 'B FAVOURS PARITY', 7: 'B FAVOURS ROW', 8: 'B NEITHER', 9: 'B INCONCLUSIVE', 10: 'B INVALID', 11: 'DIFFERENCES',
           12: 'EQUIVALENT', 13: 'INCONCLUSIVE', 14: 'INVALID', 15: 'X RESPONSIVE', 16: 'X NONE', 17: 'X INCONCLUSIVE', 18: 'X INVALID',
           19: 'M MATCHES FACTORY DIRECTION', 20: 'M CONTRADICTS FACTORY DIRECTION', 21: 'M SAME DIRECTION FOR BOTH (generic)',
           22: 'M NO NEIGHBOUR REPLIES', 23: 'M INCONCLUSIVE', 24: 'M INVALID', 25: 'M ASC NEIGHBOUR', 26: 'M DESC NEIGHBOUR',
           27: 'S IDENTITY-DEPENDENT (flips with factory direction)', 28: 'S GENERIC', 29: 'S EQUIVALENT (+-3 pp)', 30: 'S INCONCLUSIVE', 31: 'S INVALID'}
    for si, s in enumerate(sess):
        cfg = s['cfg']; mode = int(cfg.get('mode', -1))
        say(f'\n=== session {cfg.get("session", "?")}: mode {MODE.get(mode, mode)}, plan {cfg.get("plan")}, rounds {cfg.get("rounds")}, '
            f'order {cfg.get("order")}, seed {cfg.get("seed")}, settle/meas {cfg.get("settle")}/{cfg.get("meas")} slots')
        T = s['T']
        for t in T: wt.writerow([si] + [t[k] for k in T_FIELDS])
        if ww:
            for w in s['W']:
                tx, rx, dv = w['tx'].split('/'), w['rx'].split('/'), w['dev'].split('/')
                for p in range(8):
                    ww.writerow([si, w['tour'], w['trial'], STATE.get(int(w['state'])), w['ident'], p, tx[p], rx[p], w['ints'][p], w['codes'][p],
                                 w['pids'][p], w['lats'][p], w['cont'][2 * p:2 * p + 2], w['cpid'][p], dv[p], (int(w['seq0']) + p) % 120])
        for ev in s.get('I', []): say('  event:', ','.join(ev))
        steady = [t for t in T if not t['kind']]; reacq = [t for t in T if t['kind']]
        inval = Counter(REASON[t['reason']] for t in T if t['reason'])
        say(f'trials: {len(steady)} steady, {len(reacq)} reacquisition; invalid by reason {dict(inval)}; '
            f'repeats {sum(1 for t in T if t["attempt"] > 1)}; migrations {sum(t["migr"] for t in T)}')
        acq = [x for x in s['A'] if len(x) >= 8]
        if acq: say('acquisitions (ident, slots to first reply, anchor, share pm, outcome):', [(x[1], x[2], x[3], x[4], x[7]) for x in acq][:12])
        binds = [x for x in s['B'] if len(x) >= 5 and x[4] in ('ack', 'cancel')]
        if binds: say('binds (ident, outcome, A0 cycles):', [(x[1], x[4], x[5]) for x in binds])
        if not cfg:
            say('(tours logged before the first session start: idle, nothing to reconstruct)')
            recon.append(('IDLE', 'pre-session tours'))
        elif mode in (0, 6):
            # LIVE / TAG windows are continuous monitoring, not tour-aligned trials: summarised, not reconstructed
            say(f'live/tag session: {len(T)} monitoring windows, anchor success pm {[t["succ"] for t in T][:20]}')
            recon.append(('NOT RECONSTRUCTED', 'live/tag monitoring windows are not tour-aligned'))
        elif mode == 10:
            pass                  # probes are reconstructed in the mode M block below
        elif not T:
            recon.append(('NOT RECONSTRUCTED', 'no trials in this session'))
        else:
            rec = rebuild_trials(s); mism = check_trials(s, rec)
            say(f'reconstruction from window records: {len(T) - len(mism)}/{len(T)} trials match the firmware summary' +
                (f'; mismatches {mism[:5]}' if mism else ''))
            ok_all &= not mism
            recon.append(('COMPLETE' if not mism and not s['gaps'] else 'PARTIAL',
                          f'{len(T) - len(mism)}/{len(T)} trials' + (f', {s["gaps"]} log gaps' if s['gaps'] else '')))
        if reacq:
            by = defaultdict(list)
            for t in reacq: by[(t['ident'], t['cond'])].append(t['lat'])
            say('reacquisition latency (slots after the gap) by identity/condition:',
                {f'{IDB.get(i)}/c{c}': sorted(v) for (i, c), v in sorted(by.items())})
        if mode in (1, 2, 3, 4, 5, 7, 9, 11):
            K = {1: 3, 2: 3, 3: 6, 4: 2, 5: 4, 7: 6, 9: 4, 11: 5}[mode]
            fw = defaultdict(dict)
            for r in s['R']:
                fw[int(r[0])][(int(r[3]), int(r[4]))] = dict(n=int(r[5]), cls=int(r[6]), mean=int(r[7]), p=int(r[10]) / 10000)
            con = {}
            for ident in sorted(set(t['ident'] for t in steady)):
                lst = []
                prs = pairs_for(mode, K)
                nmain = 3 if mode in (1, 2, 7) else 1 if mode == 9 else 0
                for j, (x, y) in enumerate(prs):
                    d = paired(T, ident, x, y)
                    p = signflip(d) if d else 1.0
                    sm = summary(d)
                    lst.append(dict(a=x, b=y, d=d, n=len(d), mean=sm['mean'], p=p, class_raw=classify(d, p), ci95=sm['ci95'], ci90=sm['ci90']))
                # Holm over the secondary contrasts, as pre-registered
                sec = list(range(1, 3)) if nmain == 3 else list(range(nmain, len(lst)))
                adj = holm([lst[i]['p'] for i in sec]) if sec else []
                for i, c in enumerate(lst):
                    c['class'] = c['class_raw']
                    if i in sec and c['class'] in ('SIG+', 'SIG-') and not adj[sec.index(i)]: c['class'] = 'inconcl'
                con[ident] = lst
                for c in lst:
                    f = fw.get(ident, {}).get((c['a'], c['b']))
                    cls = ['invalid', 'SIG+', 'SIG-', 'EQUIV', 'inconcl']
                    m = None
                    if f:
                        m = f['n'] == c['n'] and abs(f['mean'] - int(c['mean'])) <= 1 and (c['n'] > 14 or abs(f['p'] - c['p']) < 0.0002 or c['n'] < MINP)
                        ok_all &= bool(m)
                    wc.writerow([si, IDB.get(ident), c['a'], c['b'], c['n'], round(c['mean'], 1), c['ci95'] and round(c['ci95'], 1), c['ci90'] and round(c['ci90'], 1),
                                 round(c['p'], 4), c['class'], f and f['n'], f and f['mean'], f and f['p'], f and cls[f['cls']], m])
                say(f'  {IDB.get(ident)}: ' + '; '.join(f'{c["a"]}-{c["b"]} n={c["n"]} {c["mean"]:+.0f}pm p={c["p"]:.3f} {c["class"]}' for c in lst[:4]))
            if mode == 11:
                ok_all &= payload_P(s, T, say)
                interpret_P(con, say)
            parts = verdict_parts(mode, con)
            fwv = {}
            for v in s['V']:
                fwv[v[0]] = FWV.get(int(v[1]), v[1])
            for part, v in parts.items():
                f = fwv.get(part, '-')
                same = f.endswith(v) or f == f'{part} {v}' or f.split(' ', 1)[-1] == v
                ok_all &= same
                say(f'  verdict {part}: analyzer {v} | firmware {f} | {"agree" if same else "DISAGREE"}'); wv.writerow([si, part, v, f])
        if mode == 8:
            xo, cells, l31 = verdict_X(T)
            for ident, r in xo.items():
                say(f'  TX/RX matrix {ident}: {r["verdict"]}, controls {r["controls"]}, retune {r["retune"]} '
                    f'(anchor via detour {r["anchor_retune"]}, normal {r["anchor_normal"]})')
                for fl in r['responsive_cells']: say(f'    responsive {fl}')
            say('  X NONE means no replies were heard off the anchor; it does not show that packets on other channels were not accepted.')
            cw = csv.writer(open(os.path.join(out, f'cells_X_s{si}.csv'), 'w', newline='')); cw.writerow('ident kind tx_rank rx_rank probes replies rate'.split())
            for (i, c), (n, k) in sorted(cells.items()):
                if l31: kind, tr, rr = ('control (tx suppressed, same slot and rx)' if c >= 16 else 'cell'), (c & 15) >> 2, c & 3
                else: kind, tr, rr = ('control (tx suppressed, rx anchor)' if c >= 16 else 'cell'), (c >> 2 if c < 16 else c - 16), (c & 3 if c < 16 else 0)
                cw.writerow([IDB.get(i), kind, tr, rr, n, k, round(k / n, 4) if n else ''])
            fv = [x for x in s['V'] if x[0] == 'X']
            agg = 'RESPONSIVE' if any(r['verdict'] == 'RESPONSIVE' for r in xo.values()) else 'INVALID' if any(r['verdict'] == 'INVALID' for r in xo.values()) \
                else 'NONE' if all(r['verdict'] == 'NONE' for r in xo.values()) else 'INCONCLUSIVE'
            f = FWV.get(int(fv[-1][1]), '-') if fv else '-'
            ok_all &= f == 'X ' + agg
            say(f'  verdict X: analyzer {agg} | firmware {f}'); wv.writerow([si, 'X', agg, f])
        if mode == 10:
            P = []
            iso_cfg = int(cfg.get('comp', 0) or 0)
            for p in s['P']:
                if len(p) < len(P_FIELDS) - 1 or not p[2].isdigit(): continue
                d = dict(zip(P_FIELDS, p)); d.setdefault('iso', iso_cfg)
                for k in P_FIELDS:
                    if k not in ('lat', 'cont'): d[k] = int(d[k])
                P.append(d); wp.writerow([si] + [d[k] for k in P_FIELDS])
            nok, bad = rebuild_M(s, P)
            say(f'  variant: {"ISOLATED (intervening slots suppressed)" if iso_cfg else "continuous traffic"}; reconstruction from window records: '
                f'{nok}/{len(P)} probes match' + (f'; mismatches {bad[:4]}' if bad else ''))
            ok_all &= not bad
            recon.append(('COMPLETE' if not bad and not s['gaps'] else 'PARTIAL', f'{nok}/{len(P)} probes' + (f', {s["gaps"]} log gaps' if s['gaps'] else '')))
            mgroups[iso_cfg] += [p for p in P if p['valid']]
            v, det = verdict_M(P)
            fv = [x for x in s['V'] if x[0] == 'M']
            f = FWV.get(int(fv[-1][1]), '-') if fv else '-'
            ok_all &= f == 'M ' + v
            say(f'  probes: {len(P)} ({sum(1 for p in P if p["valid"])} valid); neighbour counts {det}')
            tab = defaultdict(lambda: [0, 0])
            for p in P:
                if p['valid']: c = tab[(p['ident'], p['ctx'], p['k'], p['cr'])]; c[0] += 1; c[1] += p['len'] in (0, 1)
            cw = csv.writer(open(os.path.join(out, f'cells_M_s{si}.csv'), 'w', newline='')); cw.writerow('ident context offset_slots rank_rel_anchor probes replies'.split())
            for k, (n, h) in sorted(tab.items()): cw.writerow([IDB.get(k[0]), 'after gap' if k[1] else 'steady', k[2], k[3], n, h])
            say(f'  verdict M: analyzer {v} | firmware {f}'); wv.writerow([si, 'M', v, f])
        prof = pid_profile(s)
        if prof:
            say('  reply-PID steps by resident windows between replies on one channel (mod-4 ambiguous beyond 2):',
                {f'nR={k}': dict(sorted(v.items())) for k, v in sorted(prof.items())})
        ovr = s['O']
        if ovr: say(f'  scheduler anomalies (>50 us SEND deviation): {len(ovr)}; worst {max(abs(int(o[1])) for o in ovr)} us')
    compare_M(mgroups, say)
    say('\n=== reconstruction status ===')
    for si, (stt, det) in enumerate(recon):
        if stt != 'IDLE': say(f'  session {si}: {stt} ({det})')
    nc = sum(1 for r in recon if r[0] == 'COMPLETE'); nn = sum(1 for r in recon if r[0] == 'NOT RECONSTRUCTED')
    npart = sum(1 for r in recon if r[0] == 'PARTIAL')
    say(f'\nANALYZER CROSS-CHECK: {"PASS" if ok_all else "FAIL"}  ({nc} sessions fully reconstructed, {npart} partial, '
        f'{nn} not reconstructed; verdicts of not-reconstructed sessions are not independently verified)')
    rep.close()
    return 0 if ok_all else 1


if __name__ == '__main__':
    sys.exit(main())
