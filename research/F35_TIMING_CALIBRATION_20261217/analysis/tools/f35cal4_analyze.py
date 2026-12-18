#!/usr/bin/env python3
"""f35cal4_analyze: analysis of f35cal 4 bridge results (V13 physical timing calibration).

  py f35cal4_analyze.py RESULTS_DIR [RESULTS_DIR ...] --out REPORT_DIR

Reads results\\<request>\\runs.jsonl (+ stream_*.txt) and writes REPORT_DIR\\analysis.md, tables\\*.csv and
analysis.json. Only valid runs enter the statistics; invalid runs are listed with their reasons.

Every time is an MCU-side observation (TCNT1, 0.5 us ticks, or micros()): the moment a register state was SEEN or an SPI
command FINISHED, never an over-the-air timestamp. Histogram percentiles are reported as the upper edge of the bin in
which the percentile falls (conservative), with the bin width; maxima are exact where the firmware records them.
"""
import argparse, collections, csv, glob, json, math, os, statistics, sys

PCTS = [('median', 0.5), ('p95', 0.95), ('p99', 0.99), ('p99.9', 0.999)]
HIST_UNITS = {'det_c1': 'TX command -> TX_DS seen, cold start, first packet of dwell',
              'det_c2': 'TX command -> TX_DS seen, cold start, second packet',
              'det_w1': 'same, warm start (after a TX timeout), first packet', 'det_w2': 'warm, second packet',
              'det_s1': 'same, standby start (K=1), first packet', 'det_s2': 'standby, second packet',
              'send1': 'SEND callback execution, first packet (includes RF_CH write)', 'send2': 'SEND callback, second packet',
              'rfch': 'RF_CH write (channel change)', 'poll': 'WAIT_TX callback execution',
              'listen': 'LISTEN callback execution (console time excluded)', 'console': 'console service time',
              'turn': 'RX_EN command (TX_DS seen -> RX mode command finished)',
              'late_send': 'SEND start - programmed deadline', 'late_poll': 'WAIT_TX start - deadline',
              'late_listen': 'LISTEN start - deadline', 'per': 'SEND-to-SEND interval - scheduled period',
              'acq_det': 'A0 TX command -> TX_DS seen (bind)', 'acq_late': 'bind poll start - deadline'}


def wilson(k, n, z=1.96):
    if n == 0:
        return (float('nan'), float('nan'))
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - r) / d, (c + r) / d)


def hist_pcts(bins, origin, width, lo=0, hi=0, exact_max=None):
    n = sum(bins) + lo + hi
    out = dict(n=n, width=width, below=lo, above=hi)
    if n == 0:
        return out
    cum, i, edges = lo, 0, []
    for name, q in PCTS:
        target = q * n
        while i < len(bins) and cum + bins[i] < target:
            cum += bins[i]; i += 1
        out[name] = (origin + (i + 1) * width) if i < len(bins) else f'>{origin + len(bins) * width}'
    top = max((j for j, v in enumerate(bins) if v), default=None)
    out['max'] = exact_max if exact_max is not None else (f'>{origin + len(bins) * width}' if hi else
                                                           (origin + (top + 1) * width if top is not None else None))
    out['min_bin'] = origin + min((j for j, v in enumerate(bins) if v), default=0) * width
    return out


def load(dirs):
    runs = []
    for d in dirs:
        for f in glob.glob(os.path.join(d, '**', 'runs.jsonl'), recursive=True):
            rdir = os.path.dirname(f)
            req = json.load(open(os.path.join(rdir, 'request.json'))) if os.path.exists(os.path.join(rdir, 'request.json')) else {}
            for line in open(f):
                r = json.loads(line); r['_dir'] = rdir; r['_req'] = req
                sp = os.path.join(rdir, f'stream_r{r.get("round", 0):02d}_{r.get("cond")}.txt')
                r['_stream'] = sp if os.path.exists(sp) else None
                runs.append(r)
    return runs


def key(r):
    return (r.get('request'), r.get('cond'))


def merge(runs):
    """Sum histograms and counters of the valid runs of one condition."""
    h, rep_sum, maxima, mins = collections.defaultdict(list), collections.Counter(), {}, {}
    for r in runs:
        for name, b in r['hist'].items():
            if not h[name]:
                h[name] = [0] * len(b)
            h[name] = [x + y for x, y in zip(h[name], b)]
        for tag, kv in r['report'].items():
            for k, v in kv.items():
                if not isinstance(v, int):
                    continue
                kk = f'{tag}.{k}'
                if k in ('max', 'xmax', 'late_max', 'con_max', 'updmax', 'pmax', 'per_max', 'dmax', 'a_late_max'):
                    maxima[kk] = max(maxima.get(kk, v), v)
                elif k in ('min', 'slack_min', 'per_min', 'dmin'):
                    mins[kk] = min(mins.get(kk, v), v)
                else:
                    rep_sum[kk] += v
    return h, rep_sum, maxima, mins


def reply_rate(r):
    rep = r['report']; sch = sum(rep[f'@P{i}']['sch'] for i in range(8))
    rx = sum(rep[f'@P{i}']['E'] + rep[f'@P{i}']['S'] for i in range(8))
    return rx / sch if sch else float('nan')


def pair_rate(r):
    """Replies on the busiest position pair / scheduled opportunities of that pair (the aircraft answers one channel)."""
    rep = r['report']; best = None
    for hop in range(4):
        a, b = rep[f'@P{2 * hop}'], rep[f'@P{2 * hop + 1}']
        rx = a['E'] + a['S'] + b['E'] + b['S']; sch = a['sch'] + b['sch']
        if best is None or rx > best[0]:
            best = (rx, sch, hop, rep[f'@P{2 * hop}']['ch'])
    return dict(rate=best[0] / best[1] if best[1] else float('nan'), hop=best[2], ch=best[3])


def paired(rounds_a, rounds_b):
    """Mean difference b - a over rounds present in both, with a paired t statistic."""
    common = sorted(set(rounds_a) & set(rounds_b))
    d = [rounds_b[k] - rounds_a[k] for k in common]
    if len(d) < 2:
        return dict(pairs=len(d), mean=(d[0] if d else float('nan')), t=float('nan'))
    m = statistics.mean(d); sd = statistics.stdev(d)
    return dict(pairs=len(d), mean=m, sd=sd, t=(m / (sd / math.sqrt(len(d))) if sd > 0 else float('inf') if m else 0.0))


def ws_table(runs):
    """First-check success per scheduled W, by packet class, pooled over runs with the same (W, V, U)."""
    rows = []
    groups = collections.defaultdict(list)
    for r in runs:
        p = r['params']
        if p['U'] > 1 or True:
            groups[(p['W'], p['V'], p['U'], p['K'])].append(r)
    for (W, V, U, K), rs in sorted(groups.items()):
        for k in range(U):
            for cls in (1, 2):
                n = sum(r['hist'].get(f'ws_n{cls}', [0] * 32)[k] for r in rs)
                ok = sum(r['hist'].get(f'ws_ok{cls}', [0] * 32)[k] for r in rs)
                if n:
                    lo, hi = wilson(ok, n)
                    rows.append(dict(start='standby' if K else 'cold', W=W + k * V, packet=cls, n=n, first_ok=ok,
                                     rate=ok / n, ci_lo=lo, ci_hi=hi))
    return rows


def probe_cdf(runs):
    n = hit = None; org = 500; w = 10
    for r in runs:
        a, b = r['hist'].get('pr_n'), r['hist'].get('pr_hit')
        if not a:
            continue
        n = a if n is None else [x + y for x, y in zip(n, a)]
        hit = b if hit is None else [x + y for x, y in zip(hit, b)]
    if not n:
        return []
    return [dict(t_us=org + i * w, t_hi_us=org + (i + 1) * w, n=n[i], hit=hit[i], cdf=hit[i] / n[i],
                 ci_lo=wilson(hit[i], n[i])[0], ci_hi=wilson(hit[i], n[i])[1]) for i in range(len(n)) if n[i]]


def stream_rows(r):
    if not r.get('_stream'):
        return []
    rows = []
    for line in open(r['_stream']):
        f = line[1:].split()
        if len(f) not in (12, 16, 18):
            continue
        v = [int(x) for x in f] + [None] * (18 - len(f))
        seq, pos, det, turn, late, chk, dev, rx, pr, ph, wi, st, dl, upd, force, near, trig, pre = v
        rows.append(dict(seq=seq, pos=pos, det=det, turn=turn, late=late, checks=chk, perdev=dev, rx=rx, probe=pr,
                         probe_hit=ph, w=r['params']['W'] + wi * r['params']['V'], start=st, dl=dl, upd=upd, force=force, near=near,
                         trig=trig, pre=pre))
    return rows


def quantiles(vals):
    if not vals:
        return {}
    v = sorted(vals); n = len(v)
    q = lambda p: v[min(n - 1, int(math.ceil(p * n)) - 1)]
    return dict(n=n, median=q(0.5), p95=q(0.95), p99=q(0.99), **{'p99.9': q(0.999)}, max=v[-1], min=v[0])


def fmt(x, nd=3):
    if isinstance(x, float):
        return 'nan' if math.isnan(x) else f'{x:.{nd}f}'
    return str(x)


def write_csv(path, rows):
    if not rows:
        return
    keys = list(rows[0].keys())
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); [w.writerow(r) for r in rows]


def analyze(dirs, out):
    os.makedirs(os.path.join(out, 'tables'), exist_ok=True)
    runs = load(dirs)
    valid = [r for r in runs if r.get('valid')]
    invalid = [r for r in runs if not r.get('valid')]
    md = ['# f35cal 4: V13 physical timing calibration, analysis', '',
          f'Runs: {len(runs)} ({len(valid)} valid, {len(invalid)} invalid). Requests: '
          + ', '.join(sorted({r.get("request") for r in runs})), '',
          'All times are MCU-side observations (register state seen, SPI command finished), not over-the-air timestamps. '
          'Histogram percentiles are the upper edge of the bin containing the percentile.', '']
    J = dict(conditions={}, invalid=[dict(request=r.get('request'), cond=r.get('cond'), round=r.get('round'),
                                          validity=r.get('validity')) for r in invalid])
    if invalid:
        md += ['## Invalid runs (excluded)', '', '| request | condition | round | reasons |', '|---|---|---|---|']
        md += [f'| {r.get("request")} | {r.get("cond")} | {r.get("round")} | {"; ".join(r.get("validity", []))[:200]} |' for r in invalid]
        md += ['']
    by = collections.defaultdict(list)
    for r in valid:
        by[key(r)].append(r)

    # ---- per-condition summary and timing distributions
    summ, dist = [], []
    for (req, cond), rs in sorted(by.items()):
        h, s, mx, mn = merge(rs)
        p = rs[0]['params']; kind = rs[0]['kind']; ident = rs[0]['report'].get('@R2', {})
        row = dict(request=req, condition=cond, kind=kind, runs=len(rs), id=ident.get('id'), sel=ident.get('sel'),
                   order='V11' if p['O'] else 'V13', W=p['W'], P=p['P'], D=p['D'], R=p['R'], T=p['T'], K=p['K'], E=p['E'],
                   G=p['G'], L=p['L'], I=p['I'], sweep=f'{p["W"]}+{p["V"]}k,k<{p["U"]}' if p['U'] > 1 else '')
        if kind == 'flight':
            slots = s['@R0.slots']
            row.update(slots=slots, tx_timeouts=s['@R3.to'], first_check=s['@R3.first'] / slots if slots else None,
                       late_completions=s['@R3.late'], extra_checks=s['@R3.xchk'],
                       reply_rate=statistics.mean(reply_rate(r) for r in rs),
                       pair_rate=statistics.mean(pair_rate(r)['rate'] for r in rs),
                       reply_ch='/'.join(sorted({str(pair_rate(r)['ch']) for r in rs})),
                       crc_bad=sum(s[f'@P{i}.bad'] for i in range(8)), tel_frames=s['@R20.tel'], host_cmds=s['@R20.cmds'],
                       per_dmin=mn.get('@R18.dmin'), per_dmax=mx.get('@R18.dmax'), per_off=s['@R18.per_lo'] + s['@R18.per_hi'],
                       per_gt30=s['@R18.per_gt30'])
        else:
            row.update(attempts=s['@R23.n'], acq_ok=s['@R23.ok'], acq_to=s['@R23.to'], acq_ack=s['@R23.ack'],
                       acq_polls=s['@R23.polls'], polls_per_attempt=(s['@R23.polls'] / s['@R23.n'] if s['@R23.n'] else None),
                       acq_det_min=mn.get('@R23.min'), acq_det_max=mx.get('@R23.max'), a0_per_min=mn.get('@R24.per_min'),
                       a0_per_max=mx.get('@R24.per_max'), a0_per_off50=s['@R24.per_off50'], a0_gt30=s['@R24.per_gt30'],
                       bind_poll_late_max=mx.get('@R24.late_max'))
        row.update(sched_cb=s['@R22.cb'], sched_short=s['@R22.short'], sched_small=s['@R22.small'], sched_force=s['@R22.force'],
                   sched_upd=s['@R22.upd'], sched_long=s['@R22.long'], sched_stall=s['@R22.stall'], upd_max=mx.get('@R22.updmax'),
                   slack_min=mn.get('@R21.slack_min'), slack_bad=s['@R21.slack_bad'], con_max=mx.get('@R21.con_max'),
                   drops=s['@R21.drops'])
        summ.append(row)
        # distributions
        for name in sorted(h):
            if name.startswith(('ws_', 'pr_')):
                continue
            hd = rs[0]['hdef'].get(name, {})
            lo = hi = 0; exact = None
            if name.startswith('det_'):
                cls = ['c1', 'c2', 'w1', 'w2', 's1', 's2'].index(name[4:])
                exact = mx.get(f'@C{cls}.max') if any(r['report'].get(f'@C{cls}', {}).get('n') for r in rs) else None
            if name in ('send1', 'send2', 'listen', 'console', 'poll', 'turn', 'rfch', 'acq_det', 'late_send', 'late_poll',
                        'late_listen', 'acq_late'):
                # the last bin is an overflow bin
                b = list(h[name]); hi = b[-1]; b[-1] = 0
                d = hist_pcts(b, hd.get('origin', 0), hd.get('width', 1), 0, hi,
                              exact_max={'late_send': mx.get('@R20.late_max'), 'acq_det': mx.get('@R23.max')}.get(name))
            elif name == 'per':
                d = hist_pcts(h[name], -32, 1, s['@R18.per_lo'], s['@R18.per_hi'])
                d['dmin'], d['dmax'] = mn.get('@R18.dmin'), mx.get('@R18.dmax')
            else:
                d = hist_pcts(h[name], hd.get('origin', 0), hd.get('width', 1), 0, 0, exact)
            if d['n']:
                dist.append(dict(request=req, condition=cond, measure=name, what=HIST_UNITS.get(name, ''), **d))
    write_csv(os.path.join(out, 'tables', 'conditions.csv'), summ)
    write_csv(os.path.join(out, 'tables', 'distributions.csv'), dist)
    J['conditions'] = summ; J['distributions'] = dist

    md += ['## Conditions', '', '| request | condition | id / sel | order | W P D R | T K E G L I | runs | slots | TX timeouts | first check | pair reply rate | reply ch | period dev min/max | stalls | slack min |',
           '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for r in summ:
        if r['kind'] != 'flight':
            continue
        md.append(f'| {r["request"]} | {r["condition"]} | {r["id"]} / {r["sel"]} | {r["order"]} | {r["W"]} {r["P"]} {r["D"]} {r["R"]}{" " + r["sweep"] if r["sweep"] else ""} | '
                  f'{r["T"]} {r["K"]} {r["E"]} {r["G"]} {r["L"]} {r["I"]} | {r["runs"]} | {r["slots"]} | {r["tx_timeouts"]} | {fmt(r["first_check"], 4)} | '
                  f'{fmt(r["pair_rate"])} | {r["reply_ch"]} | {r["per_dmin"]}/{r["per_dmax"]} | {r["sched_stall"]} | {r["slack_min"]} |')
    acq = [r for r in summ if r['kind'] == 'acq']
    if acq:
        md += ['', '## Bind (A0) polling', '', '| request | condition | F / J | attempts | ok / timeout | polls per A0 | TX_DS seen min..max | A0 period min..max | short / small / stall | bind-poll late max |',
               '|---|---|---|---|---|---|---|---|---|---|']
        for r in acq:
            p = by[(r['request'], r['condition'])][0]['params']
            md.append(f'| {r["request"]} | {r["condition"]} | {p["F"]} / {p["J"]} | {r["attempts"]} | {r["acq_ok"]} / {r["acq_to"]} | {fmt(r["polls_per_attempt"], 1)} | '
                      f'{r["acq_det_min"]}..{r["acq_det_max"]} | {r["a0_per_min"]}..{r["a0_per_max"]} | {r["sched_short"]} / {r["sched_small"]} / {r["sched_stall"]} | {r["bind_poll_late_max"]} |')

    md += ['', '## Timing distributions (median / p95 / p99 / p99.9 / max, us; n = samples)', '',
           '| request | condition | measure | n | median | p95 | p99 | p99.9 | max | bin | beyond range |', '|---|---|---|---|---|---|---|---|---|---|---|']
    for d in dist:
        md.append(f'| {d["request"]} | {d["condition"]} | {d["measure"]} | {d["n"]} | {d.get("median")} | {d.get("p95")} | {d.get("p99")} | '
                  f'{d.get("p99.9")} | {d.get("max")} | {d["width"]} | {d["below"]}/{d["above"]} |')

    # ---- completion CDF (W sweep) and reply arrival CDF (probe)
    ws = ws_table([r for r in valid if r['kind'] == 'flight'])
    write_csv(os.path.join(out, 'tables', 'tx_completion_cdf.csv'), ws); J['tx_completion_cdf'] = ws
    if ws:
        md += ['', '## TX completion: first-check success vs scheduled W (cold = radio powered down before SEND)', '',
               '| start | packet | W us | n | success | 95% CI |', '|---|---|---|---|---|---|']
        for w in ws:
            if w['n'] >= 50:
                md.append(f'| {w["start"]} | {w["packet"]} | {w["W"]} | {w["n"]} | {w["rate"]:.4f} | {w["ci_lo"]:.4f}..{w["ci_hi"]:.4f} |')
    prs = collections.defaultdict(list)
    for r in valid:
        if r['kind'] == 'flight' and r['params']['L']:
            ident = r['report']['@R2']
            prs[(ident.get('id'), 'V11' if r['params']['O'] else 'V13', r['params']['W'], r['params']['K'])].append(r)
    pr_rows = []
    for (ident, order, W, K), rs in sorted(prs.items()):
        for c in probe_cdf(rs):
            pr_rows.append(dict(id=ident, order=order, W=W, K=K, **c))
    write_csv(os.path.join(out, 'tables', 'reply_arrival_cdf.csv'), pr_rows); J['reply_arrival_cdf'] = pr_rows
    if pr_rows:
        md += ['', '## Reply arrival (RX_DR seen by the probe), time after SEND, slots with a valid reply', '',
               '| id | order | W | K | first t with CDF >= 1% | 50% | 99% | 100% (n >= 30) |', '|---|---|---|---|---|---|---|---|']
        for (ident, order, W, K), rs in sorted(prs.items()):
            c = probe_cdf(rs)
            f = lambda q: next((x['t_hi_us'] for x in c if x['cdf'] >= q and x['n'] >= 30), None)
            md.append(f'| {ident} | {order} | {W} | {K} | {f(0.01)} | {f(0.5)} | {f(0.99)} | {f(1.0)} |')

    # ---- paired comparisons inside each request (interleaved rounds)
    cmp_rows = []
    reqs = collections.defaultdict(lambda: collections.defaultdict(dict))
    for r in valid:
        if r['kind'] == 'flight':
            reqs[r['request']][r['cond']][r['round']] = r
    for req, conds in sorted(reqs.items()):
        names = list(conds)
        base = 'BASE' if 'BASE' in conds else names[0]
        for c in names:
            if c == base:
                continue
            for metric, fn in (('pair_rate', lambda r: pair_rate(r)['rate']), ('first_check', lambda r: r['report']['@R3']['first'] / r['n']),
                               ('tx_timeout_rate', lambda r: r['report']['@R3']['to'] / r['n'])):
                pr = paired({k: fn(v) for k, v in conds[base].items()}, {k: fn(v) for k, v in conds[c].items()})
                cmp_rows.append(dict(request=req, base=base, condition=c, metric=metric, **pr))
    write_csv(os.path.join(out, 'tables', 'paired_comparisons.csv'), cmp_rows); J['paired'] = cmp_rows
    if cmp_rows:
        md += ['', '## Paired comparisons (condition - base, interleaved rounds)', '', '| request | base | condition | metric | pairs | mean diff | t |', '|---|---|---|---|---|---|---|']
        for c in cmp_rows:
            md.append(f'| {c["request"]} | {c["base"]} | {c["condition"]} | {c["metric"]} | {c["pairs"]} | {fmt(c["mean"], 4)} | {fmt(c.get("t"), 2)} |')

    # ---- per-channel and per-slot distributions from the raw streams
    ch_rows = []
    for (req, cond), rs in sorted(by.items()):
        per = collections.defaultdict(lambda: collections.defaultdict(list))
        for r in rs:
            chs = [r['report'][f'@P{i}']['ch'] for i in range(8)]
            for s in stream_rows(r):
                k = (s['pos'], chs[s['pos']])
                if s['det']:
                    per[k]['det'].append(s['det']); per[k]['turn'].append(s['turn'])
                per[k]['late'].append(s['late']); per[k]['perdev'].append(s['perdev'])
                per[k]['rx'].append(1 if s['rx'] in (1, 2) else 0)
        for (pos, ch), m in sorted(per.items()):
            row = dict(request=req, condition=cond, position=pos, channel=ch, packet=1 + (pos & 1), slots=len(m['late']),
                       reply_rate=sum(m['rx']) / len(m['rx']) if m['rx'] else None)
            for meas in ('det', 'turn', 'late', 'perdev'):
                for k2, v in quantiles(m[meas]).items():
                    row[f'{meas}_{k2}'] = v
            ch_rows.append(row)
    write_csv(os.path.join(out, 'tables', 'per_channel_slot.csv'), ch_rows); J['per_channel_slot'] = ch_rows
    if ch_rows:
        md += ['', '## Per channel and slot position (raw stream runs)', '',
               '| request | condition | pos | ch | n | reply rate | TX_DS seen median/p99/max | RX_EN median/max | SEND late p99/max | period dev min/max |',
               '|---|---|---|---|---|---|---|---|---|---|']
        for r in ch_rows:
            md.append(f'| {r["request"]} | {r["condition"]} | {r["position"]} | {r["channel"]} | {r["slots"]} | {fmt(r["reply_rate"])} | '
                      f'{r.get("det_median")}/{r.get("det_p99")}/{r.get("det_max")} | {r.get("turn_median")}/{r.get("turn_max")} | '
                      f'{r.get("late_p99")}/{r.get("late_max")} | {r.get("perdev_min")}/{r.get("perdev_max")} |')

    # ---- scheduler integrity
    md += ['', '## Scheduler integrity', '', '| request | condition | callbacks | short-CB | deadline < 4 us | forced upd | upd in wait | upd overran | waits > 30 ms | upd max us | slack min | slack bad | drops |',
           '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for r in summ:
        md.append(f'| {r["request"]} | {r["condition"]} | {r["sched_cb"]} | {r["sched_short"]} | {r["sched_small"]} | {r["sched_force"]} | {r["sched_upd"]} | '
                  f'{r["sched_long"]} | {r["sched_stall"]} | {r["upd_max"]} | {r["slack_min"]} | {r["slack_bad"]} | {r["drops"]} |')
    g1 = gate_g1(valid)
    if g1:
        J['gate_g1'] = g1
        md += ['', f'## Gate G1: does V13 reproduce V11\'s TX completion? **{g1["verdict"]}**', '', f'Reference: {g1["reference"]}', '',
               '| criterion | value | rule | result |', '|---|---|---|---|']
        md += [f'| {c["criterion"]} | {c["value"]} | {c["rule"]} | {c["result"]} |' for c in g1['criteria']]
    cr = correlated(valid)
    if cr:
        J['correlated'] = cr; write_csv(os.path.join(out, 'tables', 'correlated_failures.csv'), cr)
        md += ['', '## Correlated failures and scheduler phase (raw streams)', '',
               'Timer sector = TIMER2 at SEND >> 13 (8 sectors of the 32.768 ms wrap). obs/exp = observed events / expected from the per-W rate.', '',
               '| request | condition | event | slots | events | max run | P(event after event) | with / without framework update | timer sectors 0-7 | first/second packet |',
               '|---|---|---|---|---|---|---|---|---|---|']
        for c in cr:
            if c['event'].startswith('first_check'):
                md.append(f'| {c["request"]} | {c["condition"]} | {c["event"]} | {c["slots"]} | {c["events"]} | | | obs/exp {c["obs_exp_with_update"]} | {c["obs_exp_by_timer_sector"]} | obs/exp {c["obs_exp_first_packet"]} |')
            else:
                md.append(f'| {c["request"]} | {c["condition"]} | {c["event"]} | {c["slots"]} | {c["events"]} | {c.get("max_run", "")} | {fmt(c.get("p_after_event", float("nan")))} | '
                          f'{fmt(c.get("rate_with_update") or 0.0, 5)} / {fmt(c.get("rate_without_update") or 0.0, 5)} | {c.get("timer_sectors", "")} | {c.get("first_vs_second", "")} |')
    rsc = row_screen(valid)
    if rsc:
        J['row_screen'] = rsc; write_csv(os.path.join(out, 'tables', 'row_screen.csv'), rsc)
        md += ['', '## Row screen (expand a row only if its edge differs by more than 3 us from the own row)', '',
               '| id | row | sel | channels | 50 % | 99 % | 100 % | d50 | d99 | reply median us | timeouts | expand |', '|---|---|---|---|---|---|---|---|---|---|---|---|']
        md += [f'| {x["id"]} | {x["row"]} | {x["sel"]} | {x["ch"]} | {x["edge50"]} | {x["edge99"]} | {x["edge100"]} | {x["d_edge50"]} | {x["d_edge99"]} | {x["reply_median_us"]} | {x["timeouts"]} | {x["expand"]} |' for x in rsc]
    open(os.path.join(out, 'analysis.md'), 'w').write('\n'.join(md) + '\n')
    json.dump(J, open(os.path.join(out, 'analysis.json'), 'w'), indent=1, default=str)
    return J


# ---- gate G1, correlated failures, row screen (plan r3) ----------------------------------------------------------------------
G1_REF = 'Dec 14 (f35cal 3, current driver): first-check success 36.8 % at 490, 52.0 % at 495, 99.52 % at 500, 100 % at 502-530; ' \
         'continuous-poll detection 497-520 us; W520 92,000/92,000 first checks, margin about 18-20 us.'


def sweep_curve(rs):
    """Pooled first-check success per scheduled W (cold start), both packet classes together and separately."""
    out = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])      # W -> n, ok, n1, ok1, n2, ok2
    for r in rs:
        p = r['params']
        if p['U'] <= 1 or p['K']:
            continue
        for k in range(p['U']):
            W = p['W'] + k * p['V']
            for cls in (1, 2):
                n = r['hist'].get(f'ws_n{cls}', [0] * 32)[k]; ok = r['hist'].get(f'ws_ok{cls}', [0] * 32)[k]
                o = out[W]; o[0] += n; o[1] += ok; o[2 * cls] += n; o[2 * cls + 1] += ok
    return dict(sorted(out.items()))


def edges(curve, idx=(0, 1)):
    n_i, ok_i = idx
    ws = [W for W, v in curve.items() if v[n_i]]
    rate = {W: curve[W][ok_i] / curve[W][n_i] for W in ws}
    e50 = next((W for W in ws if rate[W] >= 0.5), None)
    e99 = next((W for W in ws if all(rate[x] >= 0.99 for x in ws if x >= W)), None)
    e100 = next((W for W in ws if all(rate[x] == 1.0 for x in ws if x >= W)), None)
    return dict(e50=e50, e99=e99, e100=e100, rate=rate)


def gate_g1(valid):
    rs = [r for r in valid if str(r.get('request', '')).startswith(('01-', '02-'))]
    if not rs:
        return None
    by = collections.defaultdict(list)
    for r in rs:
        by[r['cond']].append(r)
    res = []
    def crit(name, ok, value, rule):
        res.append(dict(criterion=name, value=value, rule=rule, result='pass' if ok else 'FAIL'))
    base = by.get('BASE', [])
    nb = sum(r['n'] for r in base); to = sum(r['report']['@R3']['to'] for r in base); fo = sum(r['report']['@R3']['first'] for r in base)
    crit('W520 first check (BASE)', nb >= 6000 and to == 0 and fo == nb, f'{fo}/{nb}, timeouts {to}', '>= 6,000 slots, every first check succeeds, 0 timeouts')
    cv = sweep_curve(by.get('SWEEP', []))
    if cv:
        e = edges(cv)
        r490 = e['rate'].get(490); r500 = e['rate'].get(500)
        crit('completion edge (sweep, both packets)', e['e99'] is not None and 496 <= e['e99'] <= 506,
             f'50 % at {e["e50"]}, 99 % from {e["e99"]}, 100 % from {e["e100"]} us; 490: {fmt(r490)}, 500: {fmt(r500)}',
             '99 % point within 496-506 us (Dec 14: 500)')
        crit('W520 margin', e['e100'] is not None and 520 - e['e100'] >= 12, f'{520 - e["e100"] if e["e100"] else "?"} us',
             '100 % from <= 508 us, i.e. margin >= 12 us (Dec 14: 18-20)')
        for cls, lab in ((1, 'first packet (after RF_CH write)'), (2, 'second packet (same channel)')):
            ec = edges(cv, (2 * cls, 2 * cls + 1))
            res.append(dict(criterion=f'edge, {lab}', value=f'50 % {ec["e50"]}, 99 % {ec["e99"]}, 100 % {ec["e100"]}', rule='reported (channel-switch effect)', result='info'))
    spin = by.get('SPIN', [])
    if spin:
        lo = min(r['report']['@C0']['min'] for r in spin if r['report']['@C0']['n']); hi = max(max(r['report']['@C0']['max'], r['report']['@C1']['max']) for r in spin)
        crit('continuous-poll detection range (cold)', 493 <= lo and hi <= 526, f'{lo}..{hi} us', 'within 493-526 us (Dec 14: 497-520)')
    def per(rs_):
        return (min(r['report']['@R18']['dmin'] for r in rs_), max(r['report']['@R18']['dmax'] for r in rs_),
                sum(r['report']['@R3']['to'] for r in rs_), sum(r['report']['@R22']['stall'] for r in rs_))
    if base:
        b = per(base)
        for c in ('MIN', 'STREAM'):
            if by.get(c):
                x = per(by[c])
                d = paired({r['round']: pair_rate(r)['rate'] for r in base}, {r['round']: pair_rate(r)['rate'] for r in by[c]})
                ok = x[2] == 0 and x[3] == 0 and abs(x[0] - b[0]) <= 10 and abs(x[1] - b[1]) <= 10 and not (abs(d['mean']) > 0.01 and abs(d.get('t', 0)) >= 2)
                crit(f'instrumentation: {c} vs BASE', ok, f'period dev {x[0]}..{x[1]} vs {b[0]}..{b[1]} us, timeouts {x[2]}, stalls {x[3]}, '
                     f'pair rate {fmt(d["mean"], 4)} (t {fmt(d.get("t"), 2)})', 'no timeouts or stalls, period extremes within 10 us, reception within 1 point or t < 2')
    verdict = 'AGREE' if all(r['result'] != 'FAIL' for r in res) else 'DISAGREE'
    return dict(verdict=verdict, criteria=res, reference=G1_REF)


def correlated(valid):
    """Failure clustering from the raw streams: run lengths, lag-1 dependence, and association with framework updates,
    near-zero deadlines, the scheduler timer phase (sector of the 32.768 ms TIMER2 wrap) and the packet position.
    First-check misses are stratified by scheduled W (rate depends on W), so only W where 0 < rate < 1 contribute."""
    rows = []
    for (req, cond), rs in sorted(collections.defaultdict(list, {k: v for k, v in _group(valid).items()}).items()):
        st = [s for r in rs for s in stream_rows(r)]
        if not st or st[0].get('dl') is None:
            continue
        ev = dict(timeout=lambda s: s['det'] == 0, late_send=lambda s: s['late'] > 20, period=lambda s: abs(s['perdev']) > 50,
                  near_deadline=lambda s: (s['near'] or 0) > 0)
        for name, f in ev.items():
            x = [1 if f(s) else 0 for s in st]
            k = sum(x)
            if not k:
                rows.append(dict(request=req, condition=cond, event=name, slots=len(x), events=0)); continue
            run = best = 0
            for v in x:
                run = run + 1 if v else 0; best = max(best, run)
            after = sum(1 for a, b in zip(x, x[1:]) if a and b) / max(1, sum(x[:-1]))
            upd = [s for s in st if s['upd']]; noupd = [s for s in st if not s['upd']]
            sect = collections.Counter((s['dl'] >> 13) for s, v in zip(st, x) if v)
            rows.append(dict(request=req, condition=cond, event=name, slots=len(x), events=k, rate=k / len(x), max_run=best,
                             p_after_event=after, rate_with_update=(sum(f(s) for s in upd) / len(upd)) if upd else None,
                             rate_without_update=(sum(f(s) for s in noupd) / len(noupd)) if noupd else None,
                             timer_sectors=' '.join(str(sect.get(i, 0)) for i in range(8)),
                             first_vs_second=f'{sum(1 for s, v in zip(st, x) if v and not s["pos"] & 1)}/{sum(1 for s, v in zip(st, x) if v and s["pos"] & 1)}'))
        # first-check misses inside the boundary band, observed vs expected from the per-W rate
        byw = collections.defaultdict(list)
        for s in st:
            if s['det']:
                byw[s['w']].append(s)
        band = {W: v for W, v in byw.items() if 0 < sum(1 for s in v if s['checks'] > 1) < len(v)}
        if band:
            def oe(pred):
                o = e = 0.0
                for W, v in band.items():
                    p_w = sum(1 for s in v if s['checks'] > 1) / len(v)
                    sel = [s for s in v if pred(s)]
                    o += sum(1 for s in sel if s['checks'] > 1); e += p_w * len(sel)
                return f'{o:.0f}/{e:.1f}'
            rows.append(dict(request=req, condition=cond, event='first_check_miss (boundary band)', slots=sum(len(v) for v in band.values()),
                             events=sum(1 for v in band.values() for s in v if s['checks'] > 1),
                             obs_exp_with_update=oe(lambda s: s['upd'] > 0), obs_exp_first_packet=oe(lambda s: not s['pos'] & 1),
                             obs_exp_by_timer_sector=' '.join(oe(lambda s, i=i: (s['dl'] >> 13) == i) for i in range(8)),
                             obs_exp_after_miss='n/a'))
    return rows


def _group(valid):
    g = collections.defaultdict(list)
    for r in valid:
        g[key(r)].append(r)
    return g


def row_screen(valid):
    """Rows screened with the same sweep + probe as the own row: expand a row only on a meaningful difference."""
    ref_rs = [r for r in valid if str(r.get('request', '')).startswith('01-') and r['cond'] == 'SWEEP']
    out = []
    ref = edges(sweep_curve(ref_rs)) if ref_rs else None
    for req in sorted({r['request'] for r in valid if str(r.get('request', '')).startswith('0') and '-S5' in r['request']}):
        rs = [r for r in valid if r['request'] == req]
        e = edges(sweep_curve(rs)); ident = rs[0]['report']['@R2']
        pr = probe_cdf(rs); med = next((x['t_hi_us'] for x in pr if x['cdf'] >= 0.5 and x['n'] >= 20), None)
        d50 = (e['e50'] - ref['e50']) if ref and e['e50'] and ref['e50'] else None
        d99 = (e['e99'] - ref['e99']) if ref and e['e99'] and ref['e99'] else None
        expand = (d50 is not None and abs(d50) > 3) or (d99 is not None and d99 > 3)
        out.append(dict(request=req, id=ident.get('id'), row=ident.get('row'), sel=ident.get('sel'), ch=ident.get('ch'),
                        edge50=e['e50'], edge99=e['e99'], edge100=e['e100'], d_edge50=d50, d_edge99=d99, reply_median_us=med,
                        timeouts=sum(r['report']['@R3']['to'] for r in rs), expand='YES' if expand else 'no'))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('results', nargs='+'); ap.add_argument('--out', default='f35cal4_report')
    a = ap.parse_args()
    J = analyze(a.results, a.out)
    print(f'{len(J["conditions"])} conditions, {len(J["invalid"])} invalid runs -> {os.path.join(a.out, "analysis.md")}')


if __name__ == '__main__':
    main()
