#!/usr/bin/env python3
"""Independent final verification (Dec 17 2026).

Written from scratch; it does NOT import or reuse any earlier research script.
Inputs: raw captures under NEWLY_RECOVERED_PRIMARY_CAPTURES/, the upstream git
clone (XN297Dump / SGF22 / V2X2 / CX10 sources), and the RC-Protocol-Lab git history
(for the hash recorded in commit 46e235c before the attachment was recovered).

Frozen hypothesis (unchanged):  selector = (id0 + id1 + id2) & 3
  0 -> 1324, 1 -> 1432, 2 -> 1234, 3 -> 1423   (ranks of the 4 sorted frequencies)

Usage:
  python3 independent_final_verification.py [--upstream PATH] [--redownload PATH]
Outputs (all new files):
  final_verification/independent_verification_results.json
  final_verification/VERIFICATION_TABLES.md
  final_verification/cx10_defect_simulation.csv
"""
import collections, hashlib, json, os, re, subprocess, sys, statistics, argparse, itertools, random

HERE = os.path.dirname(os.path.abspath(__file__))
CENSUS = os.path.dirname(HERE)
LAB = os.path.dirname(os.path.dirname(CENSUS))
CAP = os.path.join(CENSUS, 'NEWLY_RECOVERED_PRIMARY_CAPTURES')
OUT = os.path.join(CENSUS, 'final_verification')

ap = argparse.ArgumentParser()
ap.add_argument('--upstream', default=os.environ.get('MPM_UPSTREAM_DIR', os.path.join(os.path.dirname(LAB), 'upstream')))
ap.add_argument('--redownload', default='', help='Optional path to a fresh re-download of the TX2 attachment.')
ap.add_argument('--out', default=None, help='output directory (default: ../final_verification)')
ap.add_argument('--attraw', default=os.environ.get('XN297_TX2_ATTRAW', ''), help='Optional path to an external downloaded copy of the TX2 attachment for cross-copy hash check.')
args = ap.parse_args()

FROZEN = {0: '1324', 1: '1432', 2: '1234', 3: '1423'}
CYCLES = ['1234', '1243', '1324', '1342', '1423', '1432']  # all 6 cyclic orders of 4 items, rotated to start at rank 1

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()

def selector(id0, id1, id2):
    return (id0 + id1 + id2) & 3

# ---------------------------------------------------------------- parsing
RX2 = re.compile(r'^RX on channel:\s*(\d+), Time:\s*(\d+)us P:((?: [0-9A-F]{2})+)')
TB = re.compile(r'^Time between CH:(\d+) and CH:(\d+)')
TS = re.compile(r'^Time:\s*(\d+)us')
IDN = re.compile(r'^(\d+) RF channels identified:(.*)$')
KEEP = re.compile(r'^Keeping only RF channels with more than (\d+) packets:(.*)$')
SUMM = re.compile(r'^(\d+):\s*(\d+)us$')

def parse_session(path, which=-1):
    """Return the phase-2 packets, the phase-3 blocks and the printed summary of one AUTO session."""
    lines = open(path, encoding='utf-8', errors='replace').read().splitlines()
    starts = [i for i, l in enumerate(lines) if l.startswith('Identifying all RF channels in use.')]
    s0 = starts[which]
    end = len(lines)
    for i in range(s0 + 1, len(lines)):
        if lines[i].startswith('Identifying Sticks and features.'):
            end = i; break
    phase2 = {}; blocks = []; summary = []; ident = None; keep = None; cur = None; in_sum = False
    for i in range(s0, end):
        l = lines[i].strip()
        m = RX2.match(l)
        if m:
            phase2.setdefault(int(m[1]), []).append({'line': i + 1, 't': int(m[2]), 'p': m[3].split()}); continue
        m = IDN.match(l)
        if m: ident = {'n': int(m[1]), 'raw': m[2].strip(), 'line': i + 1}; continue
        m = KEEP.match(l)
        if m: keep = {'min': int(m[1]), 'raw': m[2].strip(), 'line': i + 1}; continue
        m = TB.match(l)
        if m:
            cur = {'ref': int(m[1]), 'tgt': int(m[2]), 'line': i + 1, 'samples': []}; blocks.append(cur); continue
        m = TS.match(l)
        if m and cur is not None and not in_sum:
            cur['samples'].append(int(m[1])); continue
        if l.startswith('Channel order:'):
            in_sum = True; continue
        m = SUMM.match(l)
        if m and in_sum:
            summary.append((int(m[1]), int(m[2])))
    return {'file': os.path.relpath(path, CENSUS), 'session_line': s0 + 1, 'phase2': phase2,
            'identified': ident, 'kept': keep, 'blocks': blocks, 'printed_summary': summary}

def burst_stats(pk):
    """period (us) and intra-burst spacing from phase-2 deltas of one channel."""
    d = [p['t'] for p in pk[1:]]
    small = [x for x in d if 500 < x < 10000]
    s = statistics.median(small) if small else None
    # period = time between first packets of consecutive bursts
    per = []; acc = 0
    for x in d:
        acc += x
        if x >= 10000:
            per.append(acc); acc = 0
    # first element of per includes partial; drop it
    per = per[1:] if len(per) > 1 else per
    P = statistics.median(per) if per else None
    sizes = []; n = 1
    for x in d:
        if x >= 10000: sizes.append(n); n = 1
        else: n += 1
    npk = statistics.mode(sizes) if sizes else None
    return P, s, npk

def classify(samples, steady, P, s, npk, tol=700):
    out = []
    for x in samples:
        lab = None
        if abs(x - steady) <= tol: lab = 'steady'
        else:
            for j in range(1, (npk or 3)):
                if abs(x - (steady - j * s)) <= tol: lab = f'ref=burst packet {j+1} (−{j}·spacing)'
                elif abs(x - (steady + j * s)) <= tol: lab = f'missed {j} target packet(s) (+{j}·spacing)'
            for n in (1, 2):
                if abs(x - (steady + n * P)) <= tol: lab = f'missed {n} cycle(s) (+{n}·period)'
                if abs(x - (steady - s + n * P)) <= tol: lab = f'ref packet 2 and missed {n} cycle(s)'
        out.append((x, lab or 'UNEXPLAINED (not a ref-to-target interval)'))
    return out

def steady_value(samples, tol=200):
    best = []
    for c in samples:
        cl = [x for x in samples if abs(x - c) <= tol]
        if len(cl) > len(best): best = cl
    return statistics.median(best), len(best)

def evaluate(sess, chans, ref):
    """Score all six cyclic orders against the measured ref->target delays."""
    chans = sorted(chans); rank = {c: i + 1 for i, c in enumerate(chans)}
    P, s, npk = burst_stats(sess['phase2'][ref])
    D = P / 4.0
    timed = {}
    for b in sess['blocks']:
        if b['ref'] != ref or b['tgt'] == ref or not b['samples']: continue
        st, n = steady_value(b['samples'])
        cls = classify(b['samples'], st, P, s, npk)
        good = [x for x, lab in cls if not lab.startswith('UNEXPLAINED')]
        timed[b['tgt']] = {'samples': b['samples'], 'classified': cls, 'steady_us': st, 'steady_n': n,
                           'min_us': min(b['samples']), 'median_us': statistics.median(b['samples']),
                           'min_uncontaminated_us': min(good) if good else None,
                           'slot_units': st / D}
    res = []
    for cyc in CYCLES:
        seq = [chans[int(ch) - 1] for ch in cyc]
        pos = {c: i for i, c in enumerate(seq)}
        k = {t: (pos[t] - pos[ref]) % 4 for t in chans if t != ref}
        ordinal_ok = all((k[a] < k[b]) == (timed[a]['steady_us'] < timed[b]['steady_us'])
                         for a, b in itertools.combinations(timed, 2))
        resid = {t: round(timed[t]['slot_units'] - k[t], 3) for t in timed}
        mx = max(abs(v) for v in resid.values()) if resid else None
        res.append({'cycle': cyc, 'sequence_from_ref': '→'.join(str(c) for c in seq[pos[ref]:] + seq[:pos[ref]]),
                    'predicted_slots': {str(t): k[t] for t in k}, 'ordinal_consistent': ordinal_ok,
                    'slot_residuals': {str(t): v for t, v in resid.items()}, 'max_abs_slot_residual': mx,
                    'slot_model_consistent': (mx is not None and mx < 0.5) and ordinal_ok})
    return {'channels': chans, 'ranks': rank, 'ref': ref, 'period_us': P, 'spacing_us': s, 'packets_per_dwell': npk,
            'dwell_us': D, 'untimed': [c for c in chans if c != ref and c not in timed],
            'timed': {str(t): v for t, v in timed.items()}, 'cycles': res,
            'ordinal_survivors': [r['cycle'] for r in res if r['ordinal_consistent']],
            'slot_survivors': [r['cycle'] for r in res if r['slot_model_consistent']]}

# ---------------------------------------------------------------- targets
T = [
  dict(key='J20', product='KF700 J20 (SGF22 J20 subtype)', id=(0x00, 0x00, 0x0B), id_txt='00 0B',
       file='in_family_stock/1097_19524056_J20TX+Plane+6v.txt', chans=[15, 30, 45, 61], ref=15, required=True),
  dict(key='CX10_4CD7', product='Cheerson CX-10 (new, red TX A)', id=(0x4C, 0x00, 0xD7), id_txt='4C D7',
       file='in_family_stock/542_hexwell_GiornoMessed_AUTO_dump.txt', chans=[55, 60, 66, 71], ref=55, required=True),
  dict(key='F35_TX2', product='SAYZON F35 TX2', id=(0x08, 0x00, 0xB1), id_txt='08 00 B1',
       file='user_own_f35_public_attachments/1231_36495741_TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt', chans=[12, 27, 42, 57], ref=12, required=True),
  dict(key='F35_TX1', product='SAYZON F35 TX1', id=(0x08, 0x00, 0x92), id_txt='08 00 92',
       file='user_own_f35_public_attachments/1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt', chans=[24, 39, 55, 71], ref=24, required=False),
  dict(key='SGF22_1F61', product='SG F22 TX#1', id=(0x1F, 0x00, 0x61), id_txt='1F 61',
       file='in_family_stock/1097_19523986_TX+airplane+VV.txt', chans=[21, 36, 52, 68], ref=21, required=False),
  dict(key='T28_Dump5', product='FMS T28 (Dump5)', id=(0x0D, 0x00, 0xB6), id_txt='0D B6',
       file='in_family_stock/655_31069818_Dump.5.-.only.TX.powered.on.txt', chans=[12, 27, 42, 57], ref=12, required=False),
  dict(key='T28_Dump3', product='FMS T28 (Dump3)', id=(0x0D, 0x00, 0xB6), id_txt='0D B6',
       file='in_family_stock/655_31052922_Dump.3.-.all.controls.moved.once.Id.txt', chans=[12, 27, 42, 57], ref=42, required=False),
]

results = {'frozen_mapping': FROZEN, 'cycles_evaluated': CYCLES, 'targets': {}}
md = ['# Verification tables (generated by scripts/independent_final_verification.py)', '']
for t in T:
    path = os.path.join(CAP, t['file'])
    sess = parse_session(path)
    ev = evaluate(sess, t['chans'], t['ref'])
    sel = selector(*t['id']); pred = FROZEN[sel]
    t_out = {'product': t['product'], 'id': t['id_txt'], 'byte_sum': sum(t['id']) & 0xFF, 'selector': sel,
             'predicted_cycle': pred, 'file': t['file'], 'sha256': sha(path), 'session_line': sess['session_line'],
             'identified_line': sess['identified'], 'kept_line': sess['kept'],
             'printed_summary': sess['printed_summary'],
             'phase3_blocks': [{'ref': b['ref'], 'tgt': b['tgt'], 'line': b['line'], 'samples': b['samples']} for b in sess['blocks']],
             'phase2_counts': {str(c): len(v) for c, v in sess['phase2'].items()}, **ev}
    t_out['prediction_in_ordinal_survivors'] = pred in ev['ordinal_survivors']
    t_out['prediction_in_slot_survivors'] = pred in ev['slot_survivors']
    results['targets'][t['key']] = t_out
    md += [f"## {t['product']} — ID {t['id_txt']}", '',
           f"File: `{t['file']}` (SHA-256 `{t_out['sha256']}`), phase-3 session from line {sess['session_line']}.", '',
           f"Phase-2 line: `{sess['identified']['raw'] if sess['identified'] else '?'}`; kept: `{sess['kept']['raw'] if sess['kept'] else '?'}`", '',
           f"Reference channel {t['ref']}: period {ev['period_us']:.0f} µs, intra-dwell spacing {ev['spacing_us']:.0f} µs, "
           f"{ev['packets_per_dwell']} packets/dwell, 4-slot dwell D = {ev['dwell_us']:.0f} µs. Untimed channels: {ev['untimed'] or 'none'}.", '',
           '| ref→target | raw samples (µs, in log order) | steady (µs) | slot = steady/D | min (XN297Dump) | per-sample classification |', '|---|---|---|---|---|---|']
    for tg, v in ev['timed'].items():
        cl = '; '.join(f"{x}: {lab}" for x, lab in v['classified'] if lab != 'steady') or 'all steady'
        md.append(f"| {t['ref']}→{tg} | {', '.join(map(str, v['samples']))} | {v['steady_us']:.0f} (n={v['steady_n']}) | {v['slot_units']:.3f} | {v['min_us']} | {cl} |")
    md += ['', f"Printed XN297Dump summary: {', '.join(f'{c}:{u}us' for c, u in sess['printed_summary'])}", '',
           f"Frozen prediction: sum=0x{t_out['byte_sum']:02X}, selector {sel} → **{pred}**", '',
           '| cycle | sequence from ref | predicted slots | ordinal test | slot residuals | max |res| | slot-model |', '|---|---|---|---|---|---|---|']
    for r in ev['cycles']:
        md.append(f"| {r['cycle']}{' (pred)' if r['cycle']==pred else ''} | {r['sequence_from_ref']} | {r['predicted_slots']} | {'pass' if r['ordinal_consistent'] else 'FAIL'} | {r['slot_residuals']} | {r['max_abs_slot_residual']} | {'pass' if r['slot_model_consistent'] else 'FAIL'} |")
    md += ['', f"Ordinal survivors: {ev['ordinal_survivors']}; slot-model survivors: {ev['slot_survivors']}.", '']

# ---------------------------------------------------------------- F35 TX2 hashes
tx2 = os.path.join(CAP, T[2]['file'])
h = {'repo_copy': {'path': os.path.relpath(tx2, LAB), 'sha256': sha(tx2), 'bytes': os.path.getsize(tx2)}}
if args.attraw and os.path.exists(args.attraw):
    h['att_raw_copy'] = {'path': args.attraw, 'sha256': sha(args.attraw), 'bytes': os.path.getsize(args.attraw)}
if args.redownload and os.path.exists(args.redownload):
    h['fresh_redownload'] = {'path': args.redownload, 'url': 'https://github.com/user-attachments/files/36495741/TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt',
                             'sha256': sha(args.redownload), 'bytes': os.path.getsize(args.redownload)}
try:
    rec = subprocess.run(['git', '-C', LAB, 'show', '46e235c'], capture_output=True, text=True).stdout
    m = re.search(r'TX2_AUTO_RAW\.txt \((\d+) bytes\) \| ([0-9a-f]{64})', rec)
    if m: h['recorded_in_46e235c_before_recovery'] = {'commit': '46e235cdac0b0e4f82fbdf3e29ba0d2f05741698', 'file_name': 'TX2_AUTO_RAW.txt', 'bytes': int(m[1]), 'sha256': m[2]}
except Exception as e:
    h['recorded_error'] = str(e)
vals = {(v['sha256'], v['bytes']) for v in h.values() if isinstance(v, dict) and 'sha256' in v}
# Correction 2026-12-17: distinguish file copies from recorded hash values, and never call a
# single available copy 'cross-copy verified'.
file_copies = {k: v for k, v in h.items() if isinstance(v, dict) and 'sha256' in v and k != 'recorded_in_46e235c_before_recovery'}
# The original user-uploaded TX2 capture is committed on other research branches of this repo.
orig = []
for ref, path in [('origin/research/pascal-dec17-auto-dumps', 'research/PASCAL_DEC17/original_captures/TX2_AUTO_RAW.txt')]:
    try:
        data = subprocess.run(['git', '-C', LAB, 'show', f'{ref}:{path}'], capture_output=True, check=True).stdout
        orig.append({'ref': ref, 'path': path, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data),
                     'git_blob': subprocess.run(['git', '-C', LAB, 'rev-parse', f'{ref}:{path}'], capture_output=True, text=True).stdout.strip()})
    except Exception as e:
        orig.append({'ref': ref, 'path': path, 'error': str(e)})
h['original_user_uploaded_capture_in_other_branch'] = orig
file_copies_all = list(file_copies.values()) + [o for o in orig if 'sha256' in o]
fc_vals = {(v['sha256'], v['bytes']) for v in file_copies_all}
h['file_copies_compared'] = len(file_copies_all)
h['cross_copy_status'] = ('cross-copy match: %d file copies agree' % len(file_copies_all)) if len(file_copies_all) >= 2 and len(fc_vals) == 1 \
    else ('single available copy: hash recorded, not cross-copy verified' if len(file_copies_all) < 2 else 'MISMATCH between file copies')
rec = h.get('recorded_in_46e235c_before_recovery')
h['recorded_hash_matches_file'] = (rec is not None and (rec['sha256'], rec['bytes']) in fc_vals)
h['user_independent_confirmation'] = 'The user reported (2026-12-17 audit of 21ac05c) independently confirming this TX2 SHA-256 against the original user-uploaded 3,183,393-byte capture.'
h.pop('all_identical', None)
results['f35_tx2_hashes'] = h

# ---------------------------------------------------------------- arithmetic checks (documented code, not factory)
def sgf22_row_documented(a, b):  # literal transcription of SGF22_initialize_txid()
    val = ((a << 8) | b) & 0xFFFF
    if a > (0xFF - b): val -= 1
    return val % 5
mism = sum(1 for a in range(256) for b in range(256) if sgf22_row_documented(a, b) != ((a + b) & 0xFF) % 5)
results['arithmetic'] = {'sgf22_row_equivalence_mismatches_over_65536': mism,
                         'note': 'Equivalence of the documented MP code to (uint8_t)(id2+id3)%5 is a mathematical identity of the MP code; it says nothing about the factory MCU.'}
hop = [[0x0C, 0x2A, 0x1B, 0x39], [0x0F, 0x2D, 0x1E, 0x3D], [0x12, 0x31, 0x21, 0x41], [0x15, 0x34, 0x24, 0x44], [0x18, 0x37, 0x27, 0x47]]
def rank_str(arr):
    s = sorted(arr); r = ''.join(str(s.index(x) + 1) for x in arr); i = r.index('1'); return r[i:] + r[:i]
results['arithmetic']['mp_runtime_cycle_per_row'] = [rank_str(r) for r in hop]
results['arithmetic']['mp_runtime_cycle_cx10_4CD7'] = rank_str([0x37, 0x42, 0x47, 0x3c])
results['arithmetic']['mp_runtime_cycle_cx10_50E1'] = rank_str([0x3b, 0x4b, 0x46, 0x41])
results['arithmetic']['mp_runtime_cycle_force_1F61'] = rank_str([0x15, 0x34, 0x24, 0x44])

# ---------------------------------------------------------------- CX-10 XN297Dump phase-3 simulation
def simulate(order, P, s, npk, offs, T_scan, t0, fix=False, n_cycles=200, jitter=None):
    """Event-driven replay of the master phase-3 state machine (XN297Dump_nrf24l01.ino case 3)
    against a synthetic TX schedule built from the CX-10 measured timing. Radio switch is instantaneous."""
    chans = sorted(order); comp = order[0]
    pk = []
    rnd = random.Random(1)
    for n in range(n_cycles):
        for c in order:
            for j in range(npk):
                pk.append((n * P + offs[c] + j * s, c))
    pk.sort()
    hfn = 0; pc = 0; radio = comp; tref = t0; sect_start = t0; tr = {c: None for c in chans}; samp = {c: [] for c in chans}
    contaminated = {c: [] for c in chans}
    i = 0
    while pk[i][0] < t0: i += 1
    force = False
    while True:
        tn, c = pk[i]
        if force or tn - sect_start > T_scan:
            ts = sect_start + T_scan if not force else tlast
            hfn += 1; force = False
            if fix: pc = 0
            if hfn >= 4: break
            radio = comp; tref = ts; sect_start = ts
            continue
        i += 1
        if c != radio: continue
        tgt = chans[hfn] if hfn else comp
        tgt = [comp] + [x for x in chans if x != comp]
        tgt = tgt[hfn]
        if pc & 1:
            dt = tn - tref
            samp[tgt].append(dt)
            if c != tgt: contaminated[tgt].append(dt)
            radio = comp
        else:
            tref = tn; radio = tgt
        pc += 1
        if pc > 24:
            pc = 0; force = True; tlast = tn
    mins = {c: min(v) for c, v in samp.items() if v and c != comp}
    meds = {c: statistics.median(v) for c, v in samp.items() if v and c != comp}
    so = [comp] + sorted(mins, key=lambda c: mins[c])
    sm = [comp] + sorted(meds, key=lambda c: meds[c])
    return {'counts': [len(samp[c]) for c in [comp] + [x for x in chans if x != comp]], 'contaminated': {str(k): v for k, v in contaminated.items() if v},
            'summary_min': so, 'summary_median': sm}

cx = results['targets']['CX10_4CD7']
offs = {55: 0}
for tg, v in cx['timed'].items():
    offs[int(tg)] = v['steady_us']
order = sorted(offs, key=lambda c: offs[c])
P, s, npk = cx['period_us'], cx['spacing_us'], cx['packets_per_dwell']
rows = []; agg = {'defective': {'runs': 0, 'carry_over': 0, 'wrong_min_summary': 0, 'wrong_median_summary': 0},
                  'fixed_reset': {'runs': 0, 'carry_over': 0, 'wrong_min_summary': 0, 'wrong_median_summary': 0}}
truth = order
for fix in (False, True):
    for Tk in [x / 10 for x in range(85, 106)]:
        for ph in range(0, 100, 5):
            r = simulate(order, P, s, npk, offs, Tk * P, 2 * P + ph / 100 * P, fix=fix)
            k = 'fixed_reset' if fix else 'defective'
            agg[k]['runs'] += 1
            co = bool(r['contaminated'])
            agg[k]['carry_over'] += co
            agg[k]['wrong_min_summary'] += r['summary_min'] != truth
            agg[k]['wrong_median_summary'] += r['summary_median'] != truth
            rows.append({'variant': k, 'T_scan_periods': Tk, 'start_phase': ph / 100, 'sample_counts': '/'.join(map(str, r['counts'])),
                         'contaminated_samples': json.dumps(r['contaminated']), 'min_summary': '-'.join(map(str, r['summary_min'])),
                         'median_summary': '-'.join(map(str, r['summary_median']))})
match = [r for r in rows if r['variant'] == 'defective' and r['sample_counts'] == '12/9/3/9']
match_cont = [r for r in match if r['contaminated_samples'] != '{}']
match_breakdown = {'with_carry_over_contamination': len(match_cont),
                   'contaminated_section': sorted({k for r in match_cont for k in json.loads(r['contaminated_samples'])}),
                   'min_summary_counts': {k: sum(1 for r in match if r['min_summary'] == k) for k in sorted({r['min_summary'] for r in match})},
                   'median_summary_counts': {k: sum(1 for r in match if r['median_summary'] == k) for k in sorted({r['median_summary'] for r in match})}}
both35 = [r for r in match if r['min_summary'] == '55-66-71-60']
both35_vals = [v for r in both35 for v in json.loads(r['contaminated_samples']).get('66', [])]
d_rows = [r for r in rows if r['variant'] == 'defective']
cx_stats = {'runs_matching_counts_and_wrong_summary': len(both35),
            'contaminated_66_values_in_those_runs': dict(sorted(collections.Counter(both35_vals).items())),
            'exact_2636_reproductions_in_those_runs': sum(v == 2636 for v in both35_vals),
            'closest_to_2636_in_those_runs': min(both35_vals, key=lambda v: abs(v - 2636)) if both35_vals else None,
            'defective_runs': len(d_rows),
            'median_summary_wrong_defective': sum(r['median_summary'] != '55-71-60-66' for r in d_rows),
            'min_summary_wrong_defective': sum(r['min_summary'] != '55-71-60-66' for r in d_rows),
            'median_summary_wrong_with_reset': sum(r['median_summary'] != '55-71-60-66' for r in rows if r['variant'] == 'fixed_reset')}
results['cx10_defect'] = {
    'true_order_from_steady_samples': order, 'tx_model': {'period_us': P, 'spacing_us': s, 'packets_per_dwell': npk, 'slot_offsets_us': offs},
    'aggregate': agg, 'runs_reproducing_logged_counts_12_9_3_9': len(match),
    'example_reproductions': match_cont[:5], 'logged_count_reproductions_breakdown': match_breakdown,
    'reproduction_vs_exact_event': cx_stats,
    'logged_summary': cx['printed_summary'],
    'summary_if_contaminated_2636_removed_min': None, 'summary_median_of_logged_samples': None}
# corrected summaries computed directly on logged samples
logged = {b['tgt']: b['samples'] for b in cx['phase3_blocks'] if b['tgt'] != 55}
clean = {c: [x for x in v if not (c == 66 and x == 2636)] for c, v in logged.items()}
results['cx10_defect']['summary_if_contaminated_2636_removed_min'] = [55] + sorted(clean, key=lambda c: min(clean[c]))
results['cx10_defect']['summary_median_of_logged_samples'] = [55] + sorted(logged, key=lambda c: statistics.median(logged[c]))
results['cx10_defect']['summary_min_of_logged_samples'] = [55] + sorted(logged, key=lambda c: min(logged[c]))
OUT = args.out or OUT
os.makedirs(OUT, exist_ok=True)
import csv
with open(os.path.join(OUT, 'cx10_defect_simulation.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
with open(os.path.join(OUT, 'independent_verification_results.json'), 'w') as f:
    json.dump(results, f, indent=1, default=str)
with open(os.path.join(OUT, 'VERIFICATION_TABLES.md'), 'w') as f:
    f.write('\n'.join(md) + '\n')
# console summary
for k, v in results['targets'].items():
    print(k, 'sel', v['selector'], 'pred', v['predicted_cycle'], 'P', round(v['period_us']), 'D', round(v['dwell_us']),
          'timed', {t: (round(x['steady_us']), round(x['slot_units'], 3), x['min_us']) for t, x in v['timed'].items()},
          'untimed', v['untimed'], 'ord', v['ordinal_survivors'], 'slot', v['slot_survivors'], 'printed', v['printed_summary'])
print('hashes', json.dumps(h, indent=0)); print('cxstats', cx_stats)
print('arith', results['arithmetic'])
print('cx10', json.dumps({k: results['cx10_defect'][k] for k in ['true_order_from_steady_samples', 'aggregate', 'runs_reproducing_logged_counts_12_9_3_9', 'summary_if_contaminated_2636_removed_min', 'summary_median_of_logged_samples', 'summary_min_of_logged_samples']}))
print('examples', results['cx10_defect']['example_reproductions'][:3]); print('breakdown', match_breakdown)
