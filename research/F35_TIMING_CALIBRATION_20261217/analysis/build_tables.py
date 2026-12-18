#!/usr/bin/env python3
"""Per-run tables for the Dec 14 (f35cal 3) and Dec 17 (f35cal 4 / A-B-A) calibration data, with every exclusion
and its reason. Reads only the raw files under ../data; writes CSV tables to ./output.

  python3 build_tables.py

Exclusion rules (applied identically to every run, decided before the summaries are computed):
  X1  bridge-invalid: the bridge's own validity list is not empty (scheduler, console, safety, histogram checks).
  X2  no-TX_DS: not one packet of the run was reported sent. The aircraft was not acknowledging (not bound, off, or
      knocked off the link); the run carries no completion-timing information. Bridge versions before 8 marked
      these runs valid; this rule excludes them retroactively.
  X3  request-cancelled / terminated: the run is the partial run of a request stopped by the operator or the bridge.
  X4  not-calibration: bind and smoke checks whose purpose was the link, not timing (kept, listed, not used for
      timing statistics).
"""
import csv, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', 'data')
OUT = os.path.join(HERE, 'output')

NOT_CAL = ('00-P0', '00b-P0', '00c-P0', '00d-P0', '5-smoke', '6-smoke', '7-smoke', 'smoke-after-standby')


def dec17_rows():
    rows = []
    base = os.path.join(DATA, 'dec17_f35cal4', 'results')
    for d in sorted(os.listdir(base)):
        summ = json.load(open(os.path.join(base, d, 'summary.json')))
        req = json.load(open(os.path.join(base, d, 'request.json')))
        path = os.path.join(base, d, 'runs.jsonl')
        lines = [l for l in open(path)] if os.path.exists(path) else []
        if not lines:
            rows.append(dict(date='2026-12-17', request=d, request_result=summ.get('result'), run='-', cond='-',
                             firmware=(summ.get('firmware') or {}).get('ver', ''), excluded='yes',
                             reason='no runs (request failed before measuring: ' + str(summ.get('result'))[:120] + ')'))
            continue
        for i, l in enumerate(lines):
            x = json.loads(l)
            rep = x.get('report', {})
            legacy = bool(x.get('legacy'))
            R = rep.get('@R1' if legacy else '@R3', {}) or {}
            p = x.get('params', {})
            replies = sum((rep.get(f'@P{k}', {}) or {}).get('E', 0) + (rep.get(f'@P{k}', {}) or {}).get('S', 0) for k in range(8))
            fw = x.get('firmware') or (summ.get('firmware') or {}).get('ver', '')
            env = x.get('env_before') or {}
            reasons = []
            if x.get('validity'):
                v = [s for s in x['validity'] if not s.startswith('no TX_DS')]
                if v:
                    reasons.append('X1 bridge-invalid: ' + '; '.join(v)[:160])
            if R.get('ok', 1) == 0:
                reasons.append('X2 no-TX_DS: aircraft not acknowledging')
            if d.startswith(NOT_CAL):
                reasons.append('X4 not-calibration (link check)')
            rows.append(dict(
                date='2026-12-17', request=d, request_result=summ.get('result', '')[:80], run=i, cond=x.get('cond'),
                round=x.get('round'), start=x.get('start'), firmware=fw.replace('@VER ', ''),
                W=p.get('W'), P=p.get('P'), D=p.get('D'), R=p.get('R'), V=p.get('V', 0), U=p.get('U', 1), K=p.get('K', 0),
                C=p.get('C', 0), O=p.get('O', 0), G=p.get('G', 0), L=p.get('L', 0), slots=x.get('n'),
                tx_ds=R.get('ok'), first_check=R.get('first'), timeouts=R.get('to'), replies=replies,
                vdd_mV=env.get('vdd_mV', ''), mcu_t_c=(env.get('t_c10') / 10 if env.get('t_c10') is not None else ''),
                bridge_valid=x.get('valid'), excluded='yes' if reasons else 'no', reason=' | '.join(reasons)))
    return rows


def dec14_rows():
    rows = []
    base = os.path.join(DATA, 'dec14_f35cal3')
    for d in sorted(os.listdir(base)):
        f = os.path.join(base, d, 'result.json')
        if d == 'manual_initial':
            for sub in sorted(os.listdir(os.path.join(base, d))):
                for i, l in enumerate(open(os.path.join(base, d, sub, 'runs.jsonl'))):
                    x = json.loads(l); rep = x.get('report', {}); R1 = rep.get('R1', {})
                    rows.append(dict(date='2026-12-14', request=f'{d}/{sub}', request_result='manual', run=i,
                                     W=(x.get('params') or {}).get('W'), P=(x.get('params') or {}).get('P'),
                                     slots=(rep.get('R0') or {}).get('slots'), tx_ds=R1.get('ok'), first_check=R1.get('first'),
                                     timeouts=R1.get('to'), excluded='yes',
                                     reason='X6 manual interactive run before the bridge (not bridge-validated)'))
            continue
        if not os.path.exists(f):
            e = json.load(open(os.path.join(base, d, 'error.json')))
            part = e.get('partial') or {}
            runs = part.get('runs', []) if isinstance(part, dict) else []
            why = f'X3 request {e.get("kind")}: {e.get("error")}'
            if not runs:
                rows.append(dict(date='2026-12-14', request=d, request_result=why[3:], run='-', excluded='yes',
                                 reason=why + ' (no completed runs)'))
                continue
            r = dict(runs=runs, firmware=part.get('firmware'), terminated=None)
            for x in runs:
                x['_why'] = why
        else:
            r = json.load(open(f))
        term = r.get('terminated')
        for i, x in enumerate(r.get('runs', [])):
            rep = x['report']; p = x.get('params', {})
            R1 = rep.get('R1', {}); R3 = rep.get('R3', {})
            replies = sum(rep.get(f'P{k}', {}).get('E', 0) + rep.get(f'P{k}', {}).get('S', 0) for k in range(8))
            per = rep.get('R14', {})
            reasons = []
            if d.startswith('L'):
                reasons.append('X5 legacy XN297 driver (cac6286): kept for the record, not used for the current-driver edge')
            if d.startswith('S'):
                reasons.append('X4 safety test (intentional stop / heartbeat loss)')
            if per.get('per_max', 0) > 4020:
                reasons.append(f'X1 scheduler: period max {per.get("per_max")} us (timer-wrap stall run)')
            if x.get('_why'):
                reasons.append(x['_why'] + ' (completed run of a cancelled request: kept, not used)')
            if term and i == len(r['runs']) - 1:
                reasons.append('X3 terminated request: ' + str(term)[:100])
            rows.append(dict(date='2026-12-14', request=d, request_result='terminated: ' + str(term)[:60] if term else 'done',
                             run=i, cond=x.get('role', ''), start=x.get('utc'), firmware=(r.get('firmware') or {}).get('identity', ''),
                             W=p.get('W'), P=p.get('P'), D=p.get('D'), R=p.get('R'), slots=x.get('slots'),
                             tx_ds=R1.get('ok'), first_check=R1.get('first'), timeouts=R1.get('to'), replies=replies,
                             cold_n=R3.get('n'), cold_first=R3.get('ok1'), det_min=R3.get('min'), det_max=R3.get('max'),
                             period_min=per.get('per_min'), period_max=per.get('per_max'),
                             excluded='yes' if reasons else 'no', reason=' | '.join(reasons)))
    return rows


def write(name, rows):
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(os.path.join(OUT, name), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    a = dec17_rows(); b = dec14_rows()
    write('runs_dec17.csv', a); write('runs_dec14.csv', b)
    ex = [r for r in a + b if r['excluded'] == 'yes']
    write('excluded_runs.csv', [dict(date=r['date'], request=r['request'], run=r['run'], cond=r.get('cond', ''), reason=r['reason']) for r in ex])
    print(f'Dec 17: {len(a)} runs, {sum(r["excluded"] == "yes" for r in a)} excluded; '
          f'Dec 14: {len(b)} runs, {sum(r["excluded"] == "yes" for r in b)} excluded')
