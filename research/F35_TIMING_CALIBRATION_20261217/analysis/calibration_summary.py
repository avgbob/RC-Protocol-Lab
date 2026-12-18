#!/usr/bin/env python3
"""Every number in REPORT.md that comes from bench data, recomputed from the raw files.

  python3 build_tables.py && python3 calibration_summary.py

Uses only runs that build_tables.py did not exclude. Writes CSV tables and summary.txt to ./output.
"""
import csv, json, math, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import f35cal4_analyze as A                                    # noqa: E402

DATA = os.path.join(HERE, '..', 'data')
OUT = os.path.join(HERE, 'output')
LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a); LOG.append(s); print(s)


def included():
    ok = set()
    for f in ('runs_dec17.csv', 'runs_dec14.csv'):
        for r in csv.DictReader(open(os.path.join(OUT, f))):
            if r['excluded'] == 'no':
                ok.add((r['request'], str(r['run'])))
    return ok


INC = None


def dec17(req):
    p = os.path.join(DATA, 'dec17_f35cal4', 'results', req, 'runs.jsonl')
    out = []
    for i, l in enumerate(open(p)):
        if (req, str(i)) in INC:
            out.append(json.loads(l))
    return out


def dec14(req):
    r = json.load(open(os.path.join(DATA, 'dec14_f35cal3', req, 'result.json')))
    return [x for i, x in enumerate(r['runs']) if (req, str(i)) in INC]


def ub95(n):
    """One-sided 95 % upper bound on a failure probability after n trials with 0 failures (exact binomial)."""
    return 1 - 0.05 ** (1 / n) if n else float('nan')


def write(name, rows):
    if not rows:
        return
    keys = list(rows[0])
    with open(os.path.join(OUT, name), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)


def pct(h, q):
    t = sum(h); c = 0
    for i, v in enumerate(h):
        c += v
        if c >= q * t:
            return i


def main():
    global INC
    INC = included()

    # ---- A-B-A: first-check success per W ---------------------------------------------------------------------------
    say('== A-B-A (2026-12-17, identity 2F 00 6A, table order O=1, 2 x 1000 slots per W per block)')
    rows = []
    blocks = (('A1 r6', 'A1-current-c', False), ('B Dec 14 binary', 'B1-dec14', True), ('A2 r6', 'A2-current', False))
    curves = {}
    for lab, req, legacy in blocks:
        agg = defaultdict(lambda: [0, 0, 0])
        env = []
        for x in dec17(req):
            R = x['report']['@R1' if legacy else '@R3']
            a = agg[x['params']['W']]; a[0] += x['n']; a[1] += R['first']; a[2] += R['to']
            if x.get('env_before'):
                env.append((x['env_before']['vdd_mV'], x['env_before']['t_c10'] / 10))
        curves[lab] = {w: a[1] / a[0] for w, a in agg.items()}
        for w in sorted(agg):
            a = agg[w]; lo, hi = A.wilson(a[1], a[0])
            rows.append(dict(block=lab, request=req, W=w, slots=a[0], first_check=a[1], rate=round(a[1] / a[0], 4),
                             wilson95_lo=round(lo, 4), wilson95_hi=round(hi, 4), timeouts=a[2]))
        say(f'  {lab:16s}', '  '.join(f'{w}:{agg[w][1] / agg[w][0]:.3f}' for w in sorted(agg)),
            f'| env vdd {min(e[0] for e in env)}-{max(e[0] for e in env)} mV, MCU {min(e[1] for e in env)}-{max(e[1] for e in env)} C' if env else '| env: not available on this console')
    write('abab_by_W.csv', rows)

    # per-class reconstruction from pooled rates (equal numbers of first and second packets; at a W where the
    # earlier class is complete, the later class's rate is 2*pooled - 1, and where the later class is at 0 the
    # earlier class's rate is 2*pooled)
    say('  per-class reconstruction (pooled = (first + second)/2):')
    for lab in curves:
        c = curves[lab]
        say(f'    {lab:16s}', '  '.join(f'{w}: first {max(0, min(1, 2 * v - 1)) if v >= 0.5 else 0:.2f} / second {min(1, 2 * v) if v <= 0.5 else 1:.2f}'
                                         for w, v in sorted(c.items())))

    # ---- Dec 14 first-check success per W (current driver, P=95, cold) ----------------------------------------------
    say('== Dec 14 f35cal 3 (current driver), first-check success per W, included runs')
    agg = defaultdict(lambda: [0, 0, 0])
    for req in sorted(os.listdir(os.path.join(DATA, 'dec14_f35cal3'))):
        if not req.startswith('E') or not os.path.exists(os.path.join(DATA, 'dec14_f35cal3', req, 'result.json')):
            continue
        for x in dec14(req):
            p = x['params']
            if p.get('P') != 95 or p.get('W', 0) < 470 or p.get('D') != 600:
                continue
            R1 = x['report']['R1']; R3 = x['report']['R3']
            a = agg[p['W']]; a[0] += R3['n']; a[1] += R3['ok1']; a[2] += R1['to']
    rows = []
    for w in sorted(agg):
        a = agg[w]
        rows.append(dict(W=w, cold_slots=a[0], first_check=a[1], rate=round(a[1] / a[0], 5) if a[0] else '', timeouts=a[2],
                         ub95_if_zero_fail=f'{ub95(a[0]):.2e}' if a[0] and a[1] == a[0] else ''))
    write('dec14_by_W.csv', rows)
    for r in rows:
        say(f'  W{r["W"]}: {r["first_check"]}/{r["cold_slots"]} = {r["rate"]}  timeouts {r["timeouts"]}')

    # ---- D3: launch trigger and per-class edges --------------------------------------------------------------------
    say('== D3 (r6, D3-c-no-standby): trigger = end of the payload write, us after SEND entry; edges per packet class')
    rows = []
    d3 = dec17('D3-c-no-standby')
    for cond in ('SW_C0', 'SW_C1'):
        sub = [r for r in d3 if r['cond'] == cond]
        cv = A.sweep_curve(sub)
        for cls, lab in ((1, 'first (RF_CH written)'), (2, 'second')):
            t = [sum(v) for v in zip(*[r['hist'][f'trig{cls}'] for r in sub])]
            e = A.edges(cv, (2 * cls, 2 * cls + 1))
            n_cls = sum(cv[w][2 * cls] for w in cv)
            med = pct(t, 0.5)
            rows.append(dict(cond=cond, packet=lab, slots=n_cls, trig_p5=pct(t, 0.05), trig_median=med, trig_p95=pct(t, 0.95),
                             trig_min=min(i for i, v in enumerate(t) if v), trig_max=max(i for i, v in enumerate(t) if v),
                             edge50_W=e['e50'], edge100_W=e['e100'], edge50_minus_trig=e['e50'] - med, edge100_minus_trig=e['e100'] - med,
                             rates=' '.join(f'{w}:{v:.2f}' for w, v in e['rate'].items())))
            say(f'  {cond} {lab:22s} n {n_cls}  trigger p5/50/95 {pct(t, .05)}/{med}/{pct(t, .95)} us  '
                f'edge 50% W{e["e50"]} 100% W{e["e100"]}  (edge - trigger: {e["e50"] - med} / {e["e100"] - med})')
    write('d3_trigger_and_edges.csv', rows)

    # ---- D1 (r3): order / jump --------------------------------------------------------------------------------------
    say('== D1 (r3, order and jump): per-class edges')
    d1 = dec17('D1-order-jump'); rows = []
    for cond in ('SW_V13', 'SW_V11'):
        cv = A.sweep_curve([r for r in d1 if r['cond'] == cond])
        for cls, lab in ((1, 'first'), (2, 'second')):
            e = A.edges(cv, (2 * cls, 2 * cls + 1))
            rows.append(dict(cond=cond, packet=lab, edge50_W=e['e50'], edge100_W=e['e100'], rates=' '.join(f'{w}:{v:.2f}' for w, v in e['rate'].items())))
            say(f'  {cond} {lab:7s} edge 50% W{e["e50"]} 100% W{e["e100"]}')
    write('d1_edges.csv', rows)

    # ---- W520 zero-failure record ---------------------------------------------------------------------------------
    say('== W520 first check, included runs with a fixed W=520 (no sweep), cold slots')
    rows = []
    tot = defaultdict(lambda: [0, 0, 0])
    for req in sorted(os.listdir(os.path.join(DATA, 'dec17_f35cal4', 'results'))):
        for x in dec17(req) if os.path.exists(os.path.join(DATA, 'dec17_f35cal4', 'results', req, 'runs.jsonl')) else []:
            p = x['params']
            if p.get('W') != 520 or p.get('U', 1) > 1 or p.get('K', 0) or p.get('P') != 95:
                continue
            legacy = bool(x.get('legacy'))
            R = x['report']['@R1' if legacy else '@R3']
            fw = 'Dec 14 binary (f35cal 3)' if legacy else (x.get('firmware') or 'f35cal 4 r3').split('build=')[-1]
            if legacy:
                fw = 'f35cal 3 (Dec 14 binary), 2026-12-17'
            elif not x.get('firmware'):
                fw = 'F35_CAL4_AETR_r3'
            t = tot[fw]; t[0] += x['n']; t[1] += R['first']; t[2] += R['to']
    for req in sorted(os.listdir(os.path.join(DATA, 'dec14_f35cal3'))):
        if not req.startswith('E') or not os.path.exists(os.path.join(DATA, 'dec14_f35cal3', req, 'result.json')):
            continue
        for x in dec14(req):
            p = x['params']
            if p.get('W') != 520 or p.get('P') != 95:
                continue
            R3 = x['report']['R3']; R1 = x['report']['R1']
            t = tot['f35cal 3, 2026-12-14']; t[0] += R3['n']; t[1] += R3['ok1']; t[2] += R1['to']
    alln = allok = 0
    for fw, (n, ok, to) in tot.items():
        rows.append(dict(firmware=fw, slots=n, first_check=ok, misses=n - ok, timeouts=to,
                         per_class_slots=n // 2, ub95_pooled=f'{ub95(n):.2e}' if ok == n else '',
                         ub95_per_class=f'{ub95(n // 2):.2e}' if ok == n else ''))
        alln += n; allok += ok
        say(f'  {fw:40s} {ok}/{n} first check, timeouts {to}; 95 % upper bound per class {ub95(n // 2):.1e}')
    say(f'  all firmware together: {allok}/{alln}; 95 % upper bound per class {ub95(alln // 2):.1e} (pools builds whose edges differ by ~6-9 us)')
    write('w520_zero_failure.csv', rows)

    # ---- D2 / S3: receive window --------------------------------------------------------------------------------
    say('== D2 (r3): first check and RX enable at W = D; reply rates (busiest pair and all positions)')
    rows = []
    d2 = dec17('D2-rx-enable')
    by = defaultdict(list)
    for x in d2:
        by[x['cond']].append(x)
    base = {x['round']: A.pair_rate(x)['rate'] for x in by['W520']}
    for c in ('W520', 'W600', 'W650', 'W700', 'W750'):
        rs = by[c]
        pr = [A.pair_rate(x) for x in rs]
        tot_rx = sum(sum(x['report'][f'@P{k}']['E'] + x['report'][f'@P{k}']['S'] for k in range(8)) for x in rs)
        tot_sch = sum(x['n'] for x in rs)
        d = A.paired(base, {x['round']: A.pair_rate(x)['rate'] for x in rs}) if c != 'W520' else {}
        rows.append(dict(cond=c, runs=len(rs), pair_rate=round(sum(p['rate'] for p in pr) / len(pr), 4),
                         reply_channels=' '.join(sorted({str(p['ch']) for p in pr})), replies_all_positions=tot_rx,
                         replies_per_slot=round(tot_rx / tot_sch, 4), paired_diff_vs_W520=round(d.get('mean', 0), 4) if d else '',
                         paired_t=round(d.get('t', 0), 2) if d and d.get('t') is not None else ''))
        say(f'  {c}: pair rate {rows[-1]["pair_rate"]}, all-position replies/slot {rows[-1]["replies_per_slot"]}, '
            f'channel {rows[-1]["reply_channels"]}, paired vs W520 {rows[-1]["paired_diff_vs_W520"]} (t {rows[-1]["paired_t"]})')
    write('d2_rx_enable.csv', rows)
    say('== S3 (r3): RX_DR probe inside the window (us after SEND entry), and R450')
    s3 = dec17('04-S3-rx')
    cdf = A.probe_cdf([x for x in s3 if x['cond'] in ('PR520', 'PR505')])
    write('s3_probe_cdf.csv', cdf)
    first = next((c for c in cdf if c['hit']), None)
    say(f'  first RX_DR seen in the {first["t_us"]}-{first["t_hi_us"]} us bin' if first else '  no probe hits')
    last_rise = [c for c in cdf if c['cdf'] > 0]
    sat = next((c for c in cdf if c['cdf'] >= max(cc['cdf'] for cc in cdf) - 1e-9), None)
    say(f'  probe hit fraction reaches its maximum ({sat["cdf"]:.3f}) from the {sat["t_us"]} us bin' if sat else '')
    b3 = {x['round']: A.pair_rate(x)['rate'] for x in s3 if x['cond'] == 'BASE'}
    for c in ('BASE', 'R450', 'PR520', 'PR505'):
        rs = [x for x in s3 if x['cond'] == c]
        d = A.paired(b3, {x['round']: A.pair_rate(x)['rate'] for x in rs}) if c != 'BASE' else None
        say(f'  {c}: pair rate {sum(A.pair_rate(x)["rate"] for x in rs) / len(rs):.4f} ({len(rs)} runs, channel '
            f'{sorted({A.pair_rate(x)["ch"] for x in rs})}), timeouts {sum(x["report"]["@R3"]["to"] for x in rs)}'
            + (f', paired vs BASE {d["mean"]:+.4f} (t {d["t"]:.2f}, {d["pairs"]} pairs)' if d else ''))

    # ---- scheduler lateness at SEND (used by the send-path model) ------------------------------------------------
    say('== SEND lateness (entry - deadline), us')
    for lab, req, legacy in blocks:
        rs = dec17(req)
        if legacy:
            n = sum(x['report']['@R17']['n'] for x in rs)
            mean_floor = sum(x['report']['@R17']['mean'] * x['report']['@R17']['n'] for x in rs) / n
            say(f'  {lab}: mean (firmware integer mean) {mean_floor:.2f}, max {max(x["report"]["@R17"]["max"] for x in rs)}')
        else:
            h = [sum(v) for v in zip(*[x['hist']['late_send'] for x in rs])]
            n = sum(h); m = sum(i * v for i, v in enumerate(h)) / n
            say(f'  {lab}: mean {m:.2f} (1 us bins, floor), max {max(i for i, v in enumerate(h) if v)}, n {n}')
    open(os.path.join(OUT, 'summary.txt'), 'w').write('\n'.join(LOG) + '\n')


if __name__ == '__main__':
    main()
