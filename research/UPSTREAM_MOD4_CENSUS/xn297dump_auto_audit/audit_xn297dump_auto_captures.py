#!/usr/bin/env python3
"""XN297Dump AUTO phase-3 packet_count carry-over defect audit.

Reproducible from the published RC-Protocol-Lab repository plus the documented
upstream GitHub attachments (listed in ../provenance/attachment_fetch_log_381.json
and in corpus_inventory.csv). Never modifies any input.

Inputs:
  1. Tracked repository captures under <repo>/research/.
  2. Inline issue/PR/comment bodies from the tracked snapshot
     <repo>/research/UPSTREAM_MOD4_CENSUS/provenance/github_issue_pr_comment_corpus_snapshot_20261217.json.gz.
  3. Optional external directory of documented GitHub attachments passed via
     --attachments-dir (or env XN297_ATTACHMENTS_DIR). Required to include the
     66 captures that live only in external upstream GitHub attachments (31 distinct
     attachment files, all URL- and SHA-256-indexed in corpus_inventory.csv and
     ../provenance/attachment_fetch_log_381.json).

Writes: XN297DUMP_AUTO_DEFECT_AUDIT.csv, xn297dump_auto_audit_details.json,
        corpus_inventory.csv  (all inside this script's directory, or --output-dir).

Neutrality: no step uses the modulo-4 hypothesis. The mod-4 prediction is only
computed afterwards, for in-family captures with a known identity, as a comparison column.
"""
import argparse, os, re, io, json, gzip, csv, hashlib, zipfile, statistics, math, sys
from collections import Counter, defaultdict, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PROVENANCE_DIR = os.path.join(REPO, 'research', 'UPSTREAM_MOD4_CENSUS', 'provenance')
CORPUS_SNAPSHOT_REL = 'research/UPSTREAM_MOD4_CENSUS/provenance/github_issue_pr_comment_corpus_snapshot_20261217.json.gz'
CORPUS_SNAPSHOT = os.path.join(REPO, CORPUS_SNAPSHOT_REL)
ATT_FETCH_LOG = os.path.join(PROVENANCE_DIR, 'attachment_fetch_log_381.json')
SKIP_DIRS = {'.git', '__pycache__'}
SKIP_EXT = ('.py', '.md', '.ino', '.bin', '.json', '.csv', '.gz', '.pyc', '.png', '.jpg', '.jpeg', '.hex', '.elf', '.h', '.lua', '.bat', '.sal', '.logicdata')
MARK3 = 'Time between CH'
MARK3B = 'Identifying RF channels order'

def sha(b): return hashlib.sha256(b).hexdigest()

# ---------------------------------------------------------------- corpus inventory
def iter_zip(zb, label, depth=0):
    try:
        z = zipfile.ZipFile(io.BytesIO(zb))
    except Exception:
        return
    for i in z.infolist():
        if i.is_dir():
            continue
        b = z.read(i)
        name = label + '!' + i.filename
        if i.filename.lower().endswith('.zip') and depth < 3:
            yield from iter_zip(b, name, depth + 1)
        elif not i.filename.lower().endswith(SKIP_EXT):
            yield name, b

def _scan_dir(base_dir, label_prefix, skip_prefix=None):
    found = []
    for root, ds, fs in os.walk(base_dir):
        ds[:] = sorted(d for d in ds if d not in SKIP_DIRS and (skip_prefix is None or not os.path.join(root, d).startswith(skip_prefix)))
        for f in sorted(fs):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, base_dir).replace(os.sep, '/')
            label = f'{label_prefix}/{rel}' if label_prefix else rel
            if f.lower().endswith('.zip'):
                for name, b in iter_zip(open(p, 'rb').read(), label):
                    t = b.decode('latin1')
                    if MARK3 in t or MARK3B in t:
                        found.append((name, b, 'zip-member'))
                continue
            if f.lower().endswith(SKIP_EXT):
                continue
            b = open(p, 'rb').read()
            t = b.decode('latin1')
            if MARK3 in t or MARK3B in t:
                found.append((label, b, 'file'))
    return found

def attachment_url_index():
    if not os.path.exists(ATT_FETCH_LOG):
        return {}
    log = json.load(open(ATT_FETCH_LOG))
    return {os.path.basename(x['file']): x for x in log}

def gather(attachments_dir=None):
    found = []   # (provenance, bytes, kind)
    # 1. Tracked repository captures under <repo>/research/
    found.extend(_scan_dir(os.path.join(REPO, 'research'), 'research', skip_prefix=HERE))
    # 2. Optional documented upstream GitHub attachments directory
    if attachments_dir:
        if not os.path.isdir(attachments_dir):
            raise FileNotFoundError(f'attachments directory not found: {attachments_dir}')
        found.extend(_scan_dir(attachments_dir, 'attachments'))
    # 3. Inline issue/PR/comment bodies from the tracked gzipped JSON snapshot (CR stripped)
    docs = doc_index()
    for d in docs:
        body = d.get('body') or ''
        if MARK3 in body or MARK3B in body:
            cid = d['url'].split('issuecomment-')[-1] if 'issuecomment-' in d['url'] else 'body'
            found.append((f"{CORPUS_SNAPSHOT_REL}#{d['kind']}:{d['num']}:{cid}:{d['user']}:{d['date'][:10]}", body.replace('\r', '').encode('utf-8'), 'inline-body'))
    uniq = OrderedDict()
    for prov, b, kind in found:
        h = sha(b)
        if h not in uniq:
            uniq[h] = {'sha256': h, 'bytes': len(b), 'data': b, 'provenance': []}
        uniq[h]['provenance'].append({'path': prov, 'kind': kind})
    return uniq

# ---------------------------------------------------------------- tokenizer
TOK = re.compile(
    r'(?P<rx>RX on channel:\s*(?P<rxch>\d+),\s*Time:\s*(?P<rxt>\d+)\s*us)'
    r'|(?P<ident>(?P<idn>\d+) RF channels identified:(?P<idl>[^\n]*))'
    r'|(?P<keep>Keeping only RF channels with (?:more than|at least) (?P<kn>\d+) packets:(?P<kl>[^\n]*))'
    r'|(?P<p3>Identifying RF channels order)'
    r'|(?P<blk>Time between CH:\s*(?P<ba>\d+) and CH:\s*(?P<bb>\d+))'
    r'|(?P<smp>Time:\s*(?P<st>\d+)\s*us)'
    r'|(?P<ord>Channel order:)'
    r'|(?P<oe>(?<![\d.:])(?P<oc>\d{1,3}):\s+(?P<ot>\d+) ?us)'
    r'|(?P<p4>Identifying Sticks and features)'
    r'|(?P<p2>Identifying all RF channels in use)'
)

def line_index(text):
    starts = [0]
    for m in re.finditer('\n', text):
        starts.append(m.end())
    return starts

def lineno(starts, off):
    import bisect
    return bisect.bisect_right(starts, off)

def parse_sessions(text):
    starts = line_index(text)
    sessions = []
    p2 = []; ident = None; keep = None
    cur = None; in_order = False
    def close():
        nonlocal cur
        if cur is not None:
            sessions.append(cur)
        cur = None
    for m in TOK.finditer(text):
        ln = lineno(starts, m.start())
        k = m.lastgroup if False else None
        if m.group('rx'):
            in_order = False
            if cur is not None and cur['blocks']:
                close(); p2 = []; ident = None; keep = None
            p2.append({'line': ln, 'ch': int(m.group('rxch')), 't': int(m.group('rxt'))})
        elif m.group('p2'):
            in_order = False
            if cur is not None: close()
            p2 = []; ident = None; keep = None
        elif m.group('ident'):
            ident = {'line': ln, 'text': m.group('idl').strip()}
        elif m.group('keep'):
            keep = {'line': ln, 'min': int(m.group('kn')), 'text': m.group('kl').strip()}
        elif m.group('p3'):
            in_order = False
            if cur is not None: close()
            cur = {'p3_line': ln, 'phase2': p2, 'ident': ident, 'keep': keep, 'blocks': [], 'printed': [], 'order_line': None}
            p2 = []
        elif m.group('blk'):
            in_order = False
            if cur is None:
                cur = {'p3_line': None, 'phase2': p2, 'ident': ident, 'keep': keep, 'blocks': [], 'printed': [], 'order_line': None}
                p2 = []
            if cur['order_line'] is not None:   # new run without marker
                close(); cur = {'p3_line': None, 'phase2': [], 'ident': None, 'keep': None, 'blocks': [], 'printed': [], 'order_line': None}
            cur['blocks'].append({'line': ln, 'ref': int(m.group('ba')), 'tgt': int(m.group('bb')), 'samples': []})
        elif m.group('smp'):
            in_order = False
            if cur is not None and cur['blocks'] and cur['order_line'] is None:
                cur['blocks'][-1]['samples'].append({'line': ln, 't': int(m.group('st'))})
        elif m.group('ord'):
            if cur is not None:
                cur['order_line'] = ln; in_order = True
        elif m.group('oe'):
            if in_order and cur is not None:
                cur['printed'].append({'line': ln, 'ch': int(m.group('oc')), 't': int(m.group('ot'))})
        elif m.group('p4'):
            in_order = False
            if cur is not None: close()
            p2 = []; ident = None; keep = None
    close()
    return sessions


# ---------------------------------------------------------------- phase-2 period structure
def parse_keep(keep, ident):
    chans, star = [], None
    src = keep['text'] if keep else (ident['text'] if ident else '')
    for m in re.finditer(r'(\d+)(\[\d+\])?(\*)?', src):
        c = int(m.group(1)); chans.append(c)
        if m.group(3): star = c
    return chans, star

def cluster_sorted(vals, ratio=1.12):
    vals = sorted(vals); cl = []
    for v in vals:
        if cl and v <= cl[-1][-1] * ratio: cl[-1].append(v)
        else: cl.append([v])
    return cl

def period_from_phase2(p2, kept):
    """Estimate repeat period P, packets/dwell m and intra-dwell packet offsets from
    Phase-2 'RX on channel' bursts (independent of Phase 3)."""
    bursts = []
    for tok in p2:
        if kept and tok['ch'] not in kept: continue
        if not bursts or bursts[-1]['ch'] != tok['ch'] or tok['t'] == 0:
            bursts.append({'ch': tok['ch'], 'iv': [], 'lines': [tok['line']]})
            if tok['t'] != 0: bursts[-1]['iv'].append(tok['t'])
        else:
            bursts[-1]['iv'].append(tok['t']); bursts[-1]['lines'].append(tok['line'])
    iv = [x for b in bursts for x in b['iv'] if x > 0]
    res = {'n_intervals': len(iv), 'bursts': len(bursts), 'mode': None, 'P': None, 'm': None, 'offsets': [0], 'small': None}
    if len(iv) < 3: return res
    cl = cluster_sorted(iv)
    n = len(iv)
    major = [c for c in cl if len(c) / n >= 0.10]
    if not major: return res
    s_cl = major[0]; s = statistics.median(s_cl)
    others = [c for c in major[1:]]
    def is_mult(c):
        r = statistics.median(c) / s; return round(r) <= 6 and abs(r - round(r)) < 0.08
    if not others or (len(s_cl) / n > 0.5 and all(is_mult(c) for c in others)):
        # one packet per dwell (or hop per packet): period = s, longer values = missed packets
        folded = [x / round(x / s) for x in iv if 1 <= round(x / s) <= 6 and abs(x / s - round(x / s)) < 0.08]
        res.update(mode='A_one_packet_per_repeat', P=statistics.median(folded), m=1, offsets=[0], small=None)
        return res
    # dwell structure: small = intra-dwell spacing cluster(s) below the first gap cluster
    gap_thr = max(s_cl) * 1.5
    per, mcount, offs = [], [], defaultdict(list)
    for b in bursts:
        run = []; prev_gap = False
        for x in b['iv']:
            if x <= gap_thr:
                run.append(x)
            else:
                if prev_gap:
                    per.append(x + sum(run)); mcount.append(len(run) + 1)
                    cum = 0
                    for i, r in enumerate(run):
                        cum += r; offs[(len(run) + 1, i + 1)].append(cum)
                prev_gap = True; run = []
        # final partial run ignored
    if not per:
        return res
    pmed = statistics.median(per)
    good = [p for p in per if abs(p - pmed) < 0.1 * pmed] or per
    m = Counter(mcount).most_common(1)[0][0]
    o = [0] + [statistics.median(offs[(m, i)]) for i in range(1, m) if offs[(m, i)]]
    res.update(mode='B_multi_packet_dwell' if m > 1 else 'A_one_packet_per_repeat(gap)', P=statistics.median(good), m=m, offsets=o, small=s,
               n_cycles=len(good), P_spread=(min(good), max(good)))
    return res

def circ(a, b, P):
    d = (a - b) % P
    return min(d, P - d)

def full_count(c0, LIM):
    return (LIM - c0) // 2 if c0 % 2 == 0 else (LIM + 1 - c0) // 2

def carry_sim(blocks, LIM):
    S = {0}; out = []
    for b in blocks:
        k = len(b['samples']); nxt = set(); info = {'start_states': sorted(S)}
        definite_timeout = True; possible_timeout = False; normal_possible = False
        for c0 in S:
            f = full_count(c0, LIM)
            if k > f: continue
            if k == f:
                normal_possible = True; definite_timeout = False
                nxt.add(0); nxt.add(LIM if f > 0 else 0)
            else:
                possible_timeout = True
                if c0 % 2 == 0:
                    nxt.update({c0 + 2 * k, c0 + 2 * k + 1})
                else:
                    nxt.update({c0 + 2 * k - 1, c0 + 2 * k} if k >= 1 else {c0})
        if not nxt:
            info['model_violation'] = True; nxt = {0}; definite_timeout = False
        info.update(k=k, full_if_c0=[full_count(c, LIM) for c in sorted(S)],
                    definite_timeout=definite_timeout and possible_timeout, possible_timeout=possible_timeout,
                    normal_end_possible=normal_possible, odd_carry_in_possible=any(c % 2 for c in S),
                    nonzero_carry_in_certain=(0 not in S))
        out.append(info); S = nxt
    return out


# ---------------------------------------------------------------- provenance dates
_DOCS = None
def doc_index():
    global _DOCS
    if _DOCS is None:
        with gzip.open(CORPUS_SNAPSHOT, 'rt', encoding='utf-8') as f:
            _DOCS = json.load(f)
    return _DOCS

def provenance_meta(provs):
    """Return (issue, date, user, doc_url) for the earliest provenance we can tie to the GitHub corpus."""
    docs = doc_index()
    best = None
    for p in provs:
        path = p['path']
        m = re.match(r'.*#(\w+):(\d+):(\w+):([^:]+):(\d{4}-\d\d-\d\d)', path)
        if m:
            cand = (m.group(5), int(m.group(2)), m.group(4), m.group(3))
        else:
            base = os.path.basename(path.split('!')[0])
            m2 = re.match(r'(\d+)_(\d+)_', base)
            cand = None
            if m2:
                key = m2.group(2)
                for d in docs:
                    b = d.get('body') or ''
                    if key in b and (('/' + key + '/') in b or ('_' + key) in b or ('comment-' + key) in d['url'] or str(d['id']) == key or ('files/' + key) in b):
                        cand = (d['date'][:10], d['num'], d['user'], str(d['id'])); break
                if cand is None:
                    for d in docs:
                        if str(d['id']) == key or d['url'].endswith(key):
                            cand = (d['date'][:10], d['num'], d['user'], str(d['id'])); break
        if cand and (best is None or cand[0] < best[0]):
            best = cand
    return best

def infer_limit(sess, date):
    ks = [len(b['samples']) for b in sess['blocks']]
    if any(k > 3 for k in ks):
        return 24, 'observed block with >3 samples => packet_count>24 build (02704205 or later)'
    if date and date < '2021-02-12':
        return 6, 'capture predates 02704205 (2021-02-12) => packet_count>6 build'
    if date:
        return 24, 'capture date on/after 02704205; no block exceeded 3 samples (limit inferred from date only)'
    return 24, 'undated; assumed current limit'

# ---------------------------------------------------------------- XN297Dump summary emulation
SENT = 0xFFFFFFFF
def emulate_summary(sess, exclude_lines=()):
    """Re-run the exact 'Channel order:' print loop of the XN297Dump build that produced the
    session, from the logged samples. New layout (190ebaef, 2025-01-13+): blocks map to
    hopping_frequency indices 0..n-1, compare_channel = starred channel, loop starts i=0 and
    inner j=1.. (index 0 is reachable only on the first pass). Old layout (86778c59..190ebaef):
    reference = index 0, blocks map to indices 1..n-1, loop starts i=1, inner j=2.."""
    blocks = sess['blocks']
    new = sess['keep'] is not None
    if new:
        tr = []
        for b in blocks:
            v = [s['t'] for s in b['samples'] if s['line'] not in exclude_lines]
            tr.append(min(v) if v else SENT)
        n = len(tr); out = []
        i = 0
        while True:
            t = tr[i]
            if t != SENT:
                nxt = i
                for j in range(1, n):
                    if t > tr[j]: nxt = j; t = tr[j]
                tr[nxt] = SENT; out.append((blocks[nxt]['tgt'], t)); i = 0
            i += 1
            if i >= n: break
        return out
    tr = [SENT]
    for b in blocks:
        v = [s['t'] for s in b['samples'] if s['line'] not in exclude_lines]
        tr.append(min(v) if v else SENT)
    n = len(tr); out = []
    i = 1
    while i < n:
        t = tr[i]
        if t != SENT:
            nxt = i
            for j in range(2, n):
                if t > tr[j]: nxt = j; t = tr[j]
            tr[nxt] = SENT; out.append((blocks[nxt - 1]['tgt'], t)); i = 0
        i += 1
    return out

def session_fingerprint(sess):
    return hashlib.sha256(json.dumps([[b['ref'], b['tgt'], [s['t'] for s in b['samples']]] for b in sess['blocks']]).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- per-block robust timing
def _dist(a, b, P):
    return circ(a, b, P) if P else abs(a - b)

def make_D(offsets):
    offs = sorted(set(round(o) for o in offsets))
    D = set()
    for a in offs:
        for b in offs:
            D.add(a - b)
    return sorted(D)

def block_lattice(samples, P, D, tol, exclude_first_from_spread=True):
    """Robust phase of one target. P=None => raw-value mode (period untrusted).
    Uses the largest cluster of residues (or raw values); never uses any hop-order model."""
    vals = [(s['t'] % P) if P else s['t'] for s in samples]
    best = None; tie = False
    for i, r in enumerate(vals):
        mem = [j for j, q in enumerate(vals) if _dist(q, r, P) <= tol]
        key = len(mem)
        if best is None or key > best[0]:
            best = (key, mem, r); tie = False
        elif key == best[0] and set(mem) != set(best[1]) and _dist(r, best[2], P) > tol:
            tie = True
    mem = best[1]
    if P:
        base = vals[mem[0]]
        unw = sorted(((vals[j] - base + P / 2) % P) - P / 2 + base for j in mem)
        center = statistics.median(unw) % P
    else:
        center = statistics.median(sorted(vals[j] for j in mem))
    # block-local jitter: spread of the non-first samples near the centre
    win = max(4 * tol, 0.05 * max(center, 1.0))
    near = [vals[j] for j in range(len(vals)) if (j > 0 or not exclude_first_from_spread) and _dist(vals[j], center, P) <= win]
    spread = (max(near) - min(near)) if (near and not P) else (max(_dist(x, center, P) for x in near) * 2 if near else 0)
    tol_b = max(tol, min(spread, 3 * tol))
    flags = []
    for j, s in enumerate(samples):
        dev = min(_dist(vals[j], (center + d) % P if P else center + d, P) for d in D)
        flags.append({'line': s['line'], 't': s['t'], 'value': round(vals[j]), 'dev': round(dev), 'consistent': dev <= tol_b,
                      'in_modal_cluster': j in mem})
    return {'center': round(center), 'support': len(mem), 'tie': tie, 'tol_block': round(tol_b), 'flags': flags}

def analyze_session(sess, date):
    out = {'phase3_marker_line': sess['p3_line'], 'order_line': sess['order_line'],
           'tool_layout': 'post-190ebaef (compare_channel, Keeping-only line)' if sess['keep'] else 'pre-190ebaef (reference = first identified channel)'}
    blocks = sess['blocks']
    if not blocks:
        out['status'] = 'no Phase-3 timing blocks'; return out
    ref = blocks[0]['ref']
    kept, star = parse_keep(sess['keep'], sess['ident'])
    p2 = period_from_phase2(sess['phase2'], kept)
    P = p2['P']; Psrc = 'phase2' if P else None
    offsets = list(p2['offsets'])
    selfb = [b for b in blocks if b['ref'] == b['tgt']]
    nonself = [s['t'] for b in blocks if b['ref'] != b['tgt'] for s in b['samples']]
    trusted = bool(P) and (not nonself or sum(t <= 1.1 * P for t in nonself) / len(nonself) >= 0.6)
    if P and selfb and trusted:
        rs = [x['t'] % P for x in selfb[0]['samples']]
        signed = [r if r < P / 2 else r - P for r in rs]
        for c in cluster_sorted([abs(x) for x in signed if abs(x) > max(250, 0.015 * P)], 1.05):
            if len(c) >= 2:
                med = statistics.median(c)
                if all(abs(med - abs(o)) > max(250, 0.015 * P) for o in offsets): offsets.append(med)
    if not trusted:
        offsets = [0]
        if selfb:
            sv = [x['t'] for x in selfb[0]['samples']]
            cls = [statistics.median(c) for c in cluster_sorted(sv, 1.05) if len(c) >= 2]
            small = [c for c in cls if c < 0.5 * statistics.median(nonself)] if nonself else cls
            offsets += small
            offsets += [a + b for a in small for b in small]
    Peff = P if trusted else None
    tol = max(250.0, 0.015 * P) if trusted else 250.0
    D = make_D(offsets)
    LIM, lim_basis = infer_limit(sess, date)
    carry = carry_sim(blocks, LIM)
    out.update(reference_channel=ref, starred_channel=star, kept_channels=kept,
               phase2_structure={k: (round(v) if isinstance(v, float) else v) for k, v in p2.items() if k not in ('offsets',)},
               intra_dwell_offsets_us=sorted(set(round(o) for o in offsets)), P_us=round(P) if P else None, P_source=Psrc,
               P_trusted_for_residues=trusted, tolerance_us=round(tol), packet_limit=LIM, packet_limit_basis=lim_basis,
               phase2_line_range=[sess['phase2'][0]['line'], sess['phase2'][-1]['line']] if sess['phase2'] else None,
               channel_list_line=(sess['keep'] or sess['ident'] or {}).get('line'))
    bd = []
    for i, (b, c) in enumerate(zip(blocks, carry)):
        d = {'block_index': i, 'header_line': b['line'], 'ref': b['ref'], 'tgt': b['tgt'], 'self_block': b['ref'] == b['tgt'],
             'n_samples': c['k'], 'carry_in_states': c['start_states'], 'expected_full_count_by_carry': c['full_if_c0'],
             'early_termination': 'definite' if c['definite_timeout'] else ('possible' if c['possible_timeout'] else 'no'),
             'odd_carry_in_possible': c['odd_carry_in_possible'], 'nonzero_carry_in_certain': c['nonzero_carry_in_certain'],
             'packet_count_model_violation': c.get('model_violation', False),
             'samples': [[s['line'], s['t']] for s in b['samples']]}
        if b['samples']:
            mn = min(b['samples'], key=lambda s: s['t'])
            d['min_sample'] = [mn['line'], mn['t']]; d['first_sample'] = [b['samples'][0]['line'], b['samples'][0]['t']]
            if d['self_block']:
                fl = []
                for s in b['samples']:
                    v = (s['t'] % Peff) if Peff else s['t']
                    if Peff:
                        dev = min(_dist(v, dd % Peff, Peff) for dd in D)
                    else:
                        dev = 0
                    fl.append({'line': s['line'], 't': s['t'], 'value': round(v), 'dev': round(dev), 'consistent': (dev <= tol) if Peff else None})
                d['sample_checks'] = fl
                d['robust_phase_us'] = 0
            else:
                lat = block_lattice(b['samples'], Peff, D, tol)
                d.update(robust_phase_us=lat['center'], modal_support=lat['support'], modal_tie=lat['tie'], tol_block_us=lat['tol_block'], sample_checks=lat['flags'])
                d['inconsistent_samples'] = [[f['line'], f['t'], f['dev']] for f in lat['flags'] if not f['consistent']]
                d['first_sample_consistent'] = lat['flags'][0]['consistent']
        bd.append(d)
    out['blocks'] = bd
    out['_P'] = Peff; out['_D'] = D; out['_tol'] = tol
    return out

# ---------------------------------------------------------------- evidence + orders (after cross-session pass)
def finalize_session(out, sess):
    bd = out.get('blocks', [])
    ref = out.get('reference_channel')
    ev = []
    bg_n = bg_bad = 0
    for d in bd:
        if d['self_block']: continue
        xc = (d.get('cross_session') or {}).get('per_sample_consistent')
        use_cross = xc is not None and ((d.get('modal_support') or 0) < 2 or d.get('modal_tie'))
        for j, f in enumerate(d.get('sample_checks', [])):
            if j == 0: continue
            bg_n += 1; bg_bad += (not (xc[j] if use_cross else f['consistent']))
    bg = (bg_bad / bg_n) if bg_n else None
    out['background_inconsistent_rate'] = round(bg, 3) if bg is not None else None
    for i, d in enumerate(bd):
        if d['self_block'] or 'first_sample_consistent' not in d: continue
        prev = bd[i - 1] if i > 0 else None
        x = d.get('cross_session', {})
        first_bad_local = not d['first_sample_consistent']
        first_bad_cross = x.get('first_sample_consistent') is False
        first_ok_cross = x.get('first_sample_consistent') is True
        if not (first_bad_local or first_bad_cross): continue
        if first_ok_cross and not first_bad_local: continue
        e = {'block_index': i, 'header_line': d['header_line'], 'ref': d['ref'], 'tgt': d['tgt'], 'first_sample': d['first_sample'],
             'first_is_block_min': d['first_sample'] == d['min_sample'], 'n_samples': d['n_samples'], 'modal_support': d.get('modal_support'),
             'carry_in_states': d['carry_in_states'], 'odd_carry_in_possible': d['odd_carry_in_possible'],
             'prev_block': ({'header_line': prev['header_line'], 'tgt': prev['tgt'], 'n_samples': prev['n_samples'], 'early_termination': prev['early_termination']} if prev else None),
             'local_dev_us': d['sample_checks'][0]['dev'], 'cross_session': x or None}
        others_bad = len(d.get('inconsistent_samples', [])) - (1 if first_bad_local else 0)
        if not d['odd_carry_in_possible']:
            e['strength'] = 'unattributable'; e['reason'] = 'first sample off-lattice but packet-count model excludes odd carry-in'
        else:
            reasons = []
            local_ok = (d.get('modal_support') or 0) >= 2 and others_bad == 0 and first_bad_local and not d.get('modal_tie')
            if d.get('modal_tie') and first_bad_cross and (x.get('other_samples_consistent_fraction') or 0) >= 0.75 and x.get('first_sample_dev_us', 0) > 3 * x.get('tolerance_us', 0):
                local_ok = True
            cross_ok = first_bad_cross and x.get('first_sample_dev_us', 0) > 3 * x.get('tolerance_us', 0) and ((x.get('other_samples_consistent_fraction') or 0) >= 0.75 or d['n_samples'] == 1)
            noisy = bg is not None and bg > 0.05
            if (local_ok or cross_ok) and not noisy and not out.get('tool_variant'):
                e['strength'] = 'strong'
            else:
                e['strength'] = 'suspected'
                if noisy: reasons.append('capture-wide off-lattice rate %.3f > 0.05' % bg)
                if out.get('tool_variant'): reasons.append('non-stock XN297Dump output variant: packet_count logic not verifiable')
                if not (local_ok or cross_ok): reasons.append('lattice support insufficient (support=%s, other off-lattice=%d, tie=%s, cross=%s)' % (d.get('modal_support'), others_bad, d.get('modal_tie'), bool(x)))
            e['reason'] = '; '.join(reasons) if reasons else 'odd carry-in possible (previous block %s-terminated) and first sample off the independently measured lattice' % (prev['early_termination'] if prev else '?')
        ev.append(e)
    out['contamination_evidence'] = ev
    # orders
    tg = [d for d in bd if not d['self_block'] and d['n_samples'] > 0]
    printed = [(e['ch'], e['t']) for e in sess['printed']]
    out['printed_entries'] = [[e['line'], e['ch'], e['t']] for e in sess['printed']]
    out['printed_order'] = [ref] + [c for c, _ in printed[1:] if c != ref] if printed else None
    em = emulate_summary(sess)
    out['emulated_summary_matches_log'] = (em == printed[1:]) if printed else None
    contaminated_lines = {e['first_sample'][0] for e in ev if e['strength'] in ('strong', 'suspected')}
    strong_lines = {e['first_sample'][0] for e in ev if e['strength'] == 'strong'}
    em_fix = emulate_summary(sess, exclude_lines=contaminated_lines)
    em_fix_strong = emulate_summary(sess, exclude_lines=strong_lines)
    out['defect_free_emulated_order'] = [ref] + [c for c, _ in em_fix if c != ref]
    out['defect_free_emulated_order_strong_only'] = [ref] + [c for c, _ in em_fix_strong if c != ref]
    em_order = [ref] + [c for c, _ in em if c != ref]
    if printed and em != printed[1:]:
        out['defect_free_emulated_order'] = None; out['defect_free_emulated_order_strong_only'] = None
    out['defect_changes_printed_order'] = (em_order != out['defect_free_emulated_order']) if out['defect_free_emulated_order'] else False
    def _conf(a, b):
        return bool(a) and bool(b) and cyc_compare(a, b).startswith('CONFLICT')
    out['defect_changes_printed_order'] = _conf(em_order, out['defect_free_emulated_order'])
    out['strong_defect_changes_printed_order'] = _conf(em_order, out['defect_free_emulated_order_strong_only'])
    # channels whose only samples are contaminated: place them at the independent cross-session phase
    cross_place = {}
    for e in ev:
        if e['strength'] not in ('strong', 'suspected'): continue
        d = bd[e['block_index']]
        clean = [f for f in d.get('sample_checks', [])[1:] if f['consistent']]
        x = d.get('cross_session') or {}
        if not clean and x.get('expected_phase_us') is not None:
            cross_place[d['tgt']] = (x['expected_phase_us'], e['strength'])
    out['cross_session_placements'] = {str(k): v[0] for k, v in cross_place.items()}
    if cross_place and out.get('printed_order'):
        ph = {}
        for d in bd:
            if not d['self_block'] and d.get('robust_phase_us') is not None and d['tgt'] not in cross_place: ph[d['tgt']] = d['robust_phase_us']
        for k, v in cross_place.items(): ph[k] = v[0]
        seq = [ref] + [t for t, _ in sorted(ph.items(), key=lambda kv: kv[1])]
        out['robust_order_with_cross_session_placement'] = seq
        if _conf(out['printed_order'], seq):
            out['defect_changes_printed_order'] = True
            if any(v[1] == 'strong' for v in cross_place.values()): out['strong_defect_changes_printed_order'] = True
    out['single_anomalous_minimum_determines_order'] = [e for e in [ {'tgt': e['tgt'], 'line': e['first_sample'][0], 't': e['first_sample'][1]} for e in ev if e['first_is_block_min'] and e['strength'] in ('strong', 'suspected')]] if out['defect_changes_printed_order'] else []
    # index-0 omission (post-190ebaef print loop)
    if sess['keep'] is not None and bd and not bd[0]['self_block'] and bd[0]['n_samples'] > 0:
        printed_chs = [c for c, _ in printed]
        out['index0_omitted_from_summary'] = bd[0]['tgt'] not in printed_chs[1:] if printed else None
    else:
        out['index0_omitted_from_summary'] = False
    rob = []
    for d in tg:
        ph = d.get('robust_phase_us')
        if ph is None: continue
        rob.append((ph, d['tgt'], d.get('modal_support'), d.get('cross_session', {}).get('expected_phase_us')))
    rob.sort()
    out['robust_order'] = [ref] + [t for _, t, _, _ in rob] if rob else None
    out['robust_phases_us'] = {str(t): ph for ph, t, _, _ in rob}
    out['robust_support'] = {str(t): s for _, t, s, _ in rob}
    span = (max(out['intra_dwell_offsets_us']) - min(out['intra_dwell_offsets_us'])) if out.get('intra_dwell_offsets_us') else 0
    amb = []
    seq = [(0, ref)] + [(ph, t) for ph, t, _, _ in rob]
    for (a, ta), (b2, tb) in zip(seq, seq[1:]):
        if b2 - a <= span + out['_tol']: amb.append([ta, tb, b2 - a])
    if out['_P'] and rob and out['_P'] - rob[-1][0] <= span + out['_tol']:
        amb.append([rob[-1][1], ref, round(out['_P'] - rob[-1][0])])
    out['adjacent_phase_ambiguities'] = amb
    out['weak_targets'] = [t for _, t, s, _ in rob if (s or 0) < 2]
    timed = {d['tgt'] for d in tg}
    out['untimed_kept_channels'] = [c for c in out.get('kept_channels', []) if c != ref and c not in timed]
    return out


# ---------------------------------------------------------------- cross-session reference phases (leave-one-out)
def cross_session_pass(items):
    """items: list of dicts with keys out, issue, dup. Only sessions with trusted period."""
    elig = [it for it in items if not it['dup'] and it['out'].get('_P') and it['out'].get('blocks')]
    def chans(o):
        return {o['reference_channel']} | {d['tgt'] for d in o['blocks'] if d['n_samples'] > 0}
    parent = list(range(len(elig)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i in range(len(elig)):
        for j in range(i + 1, len(elig)):
            a, b = elig[i], elig[j]
            if a['issue'] != b['issue']: continue
            Pa, Pb = a['out']['_P'], b['out']['_P']
            if abs(Pa - Pb) > 0.03 * Pa: continue
            if len(chans(a['out']) & chans(b['out'])) < 3: continue
            parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i in range(len(elig)): groups[find(i)].append(elig[i])
    for g in groups.values():
        if len(g) < 2: continue
        geqs = []
        for other in g:
            for d in other['out']['blocks']:
                if d['self_block'] or (d.get('modal_support') or 0) < 2 or d.get('modal_tie') or d.get('robust_phase_us') is None: continue
                geqs.append((d['ref'], d['tgt'], d['robust_phase_us'], other['out']['_label'], d['header_line']))
        for it in g:
            o = it['out']; P = o['_P']
            for d in o['blocks']:
                if d['self_block'] or d['n_samples'] == 0: continue
                # leave-one-block-out: every equation except the block under test
                eqs = [e for e in geqs if not (e[3] == o['_label'] and e[4] == d['header_line'])]
                if not any(e[3] != o['_label'] for e in eqs): continue
                start = d['ref']
                ab = {start: 0.0}
                changed = True
                while changed:
                    changed = False
                    for r, t, ph, _, _ in eqs:
                        if r in ab and t not in ab: ab[t] = (ab[r] + ph) % P; changed = True
                        elif t in ab and r not in ab: ab[r] = (ab[t] - ph) % P; changed = True
                if d['tgt'] not in ab: continue
                exp = (ab[d['tgt']] - ab[d['ref']]) % P
                tolc = max(d.get('tol_block_us', o['_tol']), 1.5 * o['_tol'])
                devs = [min(circ(s[1] % P, (exp + dd) % P, P) for dd in o['_D']) for s in d['samples']]
                okf = [v <= tolc for v in devs]
                d['cross_session'] = {'expected_phase_us': round(exp), 'tolerance_us': round(tolc), 'sessions_used': sorted({e[3] for e in eqs}),
                                      'first_sample_dev_us': round(devs[0]), 'first_sample_consistent': okf[0],
                                      'other_samples_consistent_fraction': round(sum(okf[1:]) / len(okf[1:]), 3) if len(okf) > 1 else None,
                                      'per_sample_consistent': okf}
                if (d.get('modal_support') or 0) < 2 or d.get('modal_tie'):
                    good = [s[1] % P for s, k in zip(d['samples'], okf) if k]
                    if good:
                        d['robust_phase_us'] = round(statistics.median(good)); d['robust_phase_source'] = 'in-session samples consistent with cross-session expectation'
                    else:
                        d['robust_phase_source'] = 'unresolved: no in-session sample matches cross-session expectation'
                        d['robust_phase_in_session_modal_us'] = d.get('robust_phase_us'); d['robust_phase_us'] = None

# ---------------------------------------------------------------- capture metadata (identity / upstream implementation)
UP = 'upstream/Multiprotocol/'
SGF22_ROWS = [[12, 42, 27, 57], [15, 45, 30, 61], [18, 49, 33, 65], [21, 52, 36, 68], [24, 55, 39, 71]]
def sgf22_row(id2, id3):
    val = (id2 << 8) | id3
    if id2 > 0xFF - id3: val -= 1
    return val % 5
IN_FAMILY = {  # sha prefix -> (product, tx id bytes, upstream order, upstream ref)
    'ac20fe3b': ('SG F22 TX#1 (SGF22)', [0x1F, 0x61], [21, 52, 36, 68], UP + 'SGF22_nrf24l01.ino:171-174 (FORCE_SGF22_ORIGINAL_ID array 21,52,36,68; also hop[] row 3, lines 153-160)'),
    'de458293': ('KF700 J20 (SGF22/J20)', [0x00, 0x0B], SGF22_ROWS[sgf22_row(0x00, 0x0B)], UP + 'SGF22_nrf24l01.ino:147-160 (hop[] row %d, array index order)' % sgf22_row(0x00, 0x0B)),
    '9b81c7bc': ('FMS T28 Dump5 (SGF22/T28)', [0x0D, 0xB6], SGF22_ROWS[sgf22_row(0x0D, 0xB6)], UP + 'SGF22_nrf24l01.ino:147-160 (hop[] row %d)' % sgf22_row(0x0D, 0xB6)),
    '64f72017': ('FMS T28 Dump3 (SGF22/T28)', [0x0D, 0xB6], SGF22_ROWS[sgf22_row(0x0D, 0xB6)], UP + 'SGF22_nrf24l01.ino:147-160 (hop[] row %d)' % sgf22_row(0x0D, 0xB6)),
    '108712c9': ('FMS T28 Dump2 (SGF22/T28)', [0x0D, 0xB6], SGF22_ROWS[sgf22_row(0x0D, 0xB6)], UP + 'SGF22_nrf24l01.ino:147-160 (hop[] row %d)' % sgf22_row(0x0D, 0xB6)),
    'e536216f': ('FMS T28 Dump4 bind held (SGF22/T28)', [0x0D, 0xB6], SGF22_ROWS[sgf22_row(0x0D, 0xB6)], UP + 'SGF22_nrf24l01.ino:147-160'),
    '995c8f26': ('FMS T28 Dump1 (SGF22/T28)', [0x0D, 0xB6], SGF22_ROWS[sgf22_row(0x0D, 0xB6)], UP + 'SGF22_nrf24l01.ino:147-160'),
    'afec203a': ('FMS T28 inline attempt (SGF22/T28)', [0x0D, 0xB6], SGF22_ROWS[sgf22_row(0x0D, 0xB6)], UP + 'SGF22_nrf24l01.ino:147-160'),
    'fee3e088': ('Cheerson CX-10 red TX A (SGF22/CX10)', [0x4C, 0xD7], [55, 66, 71, 60], UP + 'SGF22_nrf24l01.ino:175-182 (FORCE_SGF22_CX10_ORIGINAL_ID array 0x37,0x42,0x47,0x3c = 55,66,71,60)'),
    'b5c66412': ('Cheerson CX-10 red bind dump (SGF22/CX10)', None, None, UP + 'SGF22_nrf24l01.ino:32 (CX10 bind channel 48)'),
    '11c1928f': ('SG F22 TX#2 (SGF22)', [0x2A, 0xDE], SGF22_ROWS[sgf22_row(0x2A, 0xDE)], UP + 'SGF22_nrf24l01.ino:147-160 (hop[] row %d)' % sgf22_row(0x2A, 0xDE)),
    'ad513d4f': ('SAYZON F35 TX1 (PR #1231 SGF22/F35 only)', [0x08, 0x00, 0x92], None, 'not in upstream master 85810ab2 (F35 exists only in PR #1231)'),
    '4f911532': ('SAYZON F35 TX2 (PR #1231 SGF22/F35 only)', [0x08, 0x00, 0xB1], None, 'not in upstream master 85810ab2 (F35 exists only in PR #1231)'),
    '638848ef': ('SAYZON F35 2026-10-02 single-channel session', None, None, 'not in upstream master'),
}
ISSUE_META = {
    356: ('Eachine Q90C', 'Q90C', None, UP + 'Q90C_ccnrf.ino'),
    407: ('Realacc R11 (MX5323)', 'REALACC', None, UP + 'REALACC_nrf24l01.ino:92-94,131-135 (5-entry table, index order)'),
    610: ('WLtoys F949G Cessna 182 board', 'MT99XX/F949G', 'ascending', UP + 'MT99xx_ccnrf.ino:333-337,452-456,476-478 (table 2+10i / 72-10i + offset; F949G skips every other entry => ascending 8-channel traversal)'),
    655: ('FMS PA18 540mm (2022, Zebble)', 'MT99XX/PA18', 'ascending', UP + 'MT99xx_ccnrf.ino:333-337,452-456 (PA18 skips every other entry => ascending)'),
    683: ('Propel remote (XN297L)', 'Propel', None, UP + 'Propel_nrf24l01.ino'),
    704: ('Fei Xiong FX620', 'FX/FX620', [24, 34, 44, 54], UP + 'FX_nrf24l01.ino:88-91,342-353 (base+10i, &3 index traversal; comment "on dump: 24 34 44 54")'),
    793: ('ZC-Z50 Cessna', 'KF606/ZCZ50', None, UP + 'KF606_ccnrf.ino:47-48 (2 RF channels, toggled)'),
    798: ('unidentified (issue #798)', 'unknown', None, 'no upstream implementation identified'),
    801: ('FX9630 J20 jet', 'FX/FX9630', [19, 26, 56], UP + 'FX_nrf24l01.ino:73-80,366-378 (3 channels; FORCE_FX9630_ID 19,26,56)'),
    902: ('GA-4H generic controller', 'unknown', None, 'no upstream implementation identified'),
    1048: ('JJRC H36', 'H36', [54, 58, 49, 43], UP + 'H36_nrf24l01.ino:37-39,88-89 (forced dump channels 54,58,49,43; &3 index traversal)'),
    1054: ('Eachine EAT15 / Pinecone SG-1205', 'UDIRC', [45, 59, 52, 67], UP + 'UDIRC_ccnrf.ino:41-44,110-113 (45,59,52,67; &3 index traversal)'),
    1057: ('YuXiang E190', 'YUXIANG', None, UP + 'Yuxiang_nrf24l01.ino:54-58,120-137 (4 computed channels, index traversal)'),
    1062: ('XK A280 / X5S', 'V911S/A280', None, UP + 'V911S_ccnrf.ino:51-66,130-200'),
    1069: ('Park10 (WLtoys A160) J3 Cub', 'XK2/P10', None, UP + 'XK2_ccnrf.ino:133 (start+4i)'),
    1097: ('SGF22 family', 'SGF22', None, UP + 'SGF22_nrf24l01.ino'),
    1103: ('QF009 SU35', 'MT99XX/QF009 (per grep)', None, UP + 'MT99xx_ccnrf.ino (QF009 references)'),
    1120: ('WPL D12 KEI truck', 'WPL', None, UP + 'WPL_nrf24l01.ino:33-35,84,89 (23,37,70,54 and 12,42,61,29; &3 index traversal)'),
    1149: ('BM26 P51', 'FX/FX_BM26', None, UP + 'FX_nrf24l01.ino:366-372 (ch0=0x0C, other two sent during bind)'),
    1194: ('88RC drift car / Jiabaile', '88RC (none) / JIABAILE', None, UP + 'JIABAILE_nrf24l01.ino:58-61 (3 channels) for Jiabaile captures; no 88RC implementation'),
    1196: ('SAYZON F35', 'SGF22/F35 (PR #1231)', None, 'not in upstream master'),
    1231: ('SAYZON F35', 'SGF22/F35 (PR #1231)', None, 'not in upstream master'),
}
WPL_ORDERS = [[23, 37, 70, 54], [12, 42, 61, 29]]
MOD4 = {0: '1324', 1: '1432', 2: '1234', 3: '1423'}

def mod4_prediction(idb, chset):
    if not idb or not chset or len(chset) != 4: return None, None
    sel = sum(idb) & 3
    s = sorted(chset)
    return sel, [s[int(c) - 1] for c in MOD4[sel]]

def cyc_compare(a, b):
    if not a or not b: return 'n/a'
    common = [c for c in a if c in b]
    if len(set(common)) < 3: return 'not comparable (<3 shared channels)'
    pa = [c for c in a if c in common]; pb = [c for c in b if c in common]
    i = pb.index(pa[0]); pb = pb[i:] + pb[:i]
    full = len(set(a)) == len(set(b)) == len(set(common))
    if pa == pb: return 'match' if full else 'consistent on %d shared channels' % len(common)
    return 'CONFLICT' if full else 'CONFLICT on %d shared channels' % len(common)

def ascending_like(chs):
    s = sorted(chs); i = s.index(chs[0]); return s[i:] + s[:i]


# ---------------------------------------------------------------- classification
def classify(o, sess):
    ev = o.get('contamination_evidence', [])
    strong = [e for e in ev if e['strength'] == 'strong']
    susp = [e for e in ev if e['strength'] == 'suspected']
    tg = [d for d in o.get('blocks', []) if not d['self_block'] and d['n_samples'] > 0]
    def good(d):
        if d.get('robust_phase_us') is None: return False
        if (d.get('modal_support') or 0) >= 2 and not d.get('modal_tie'): return True
        x = d.get('cross_session') or {}
        return d.get('robust_phase_source', '').startswith('in-session samples consistent')
    good_t = [d for d in tg if good(d)]
    n_ch = 1 + len(tg)
    unattr = [e for e in ev if e['strength'] == 'unattributable']
    if strong:
        degenerate = [a for a in (o.get('adjacent_phase_ambiguities') or []) if a[2] <= (o.get('tolerance_us') or 250)]
        o['degenerate_phase_pairs'] = degenerate
        cls = 'Corrected traversal' if (o['strong_defect_changes_printed_order'] and not degenerate) else 'Strongly supported contamination'
        both = [e for e in strong if (e.get('modal_support') or 0) >= 3 and (e.get('cross_session') or {}).get('first_sample_consistent') is False]
        conf = 'High' if (both or all((e.get('modal_support') or 0) >= 5 for e in strong)) else 'Medium'
        return cls, conf
    if susp:
        return 'Suspected contamination', 'Low' if (o.get('background_inconsistent_rate') or 0) > 0.05 else 'Medium'
    if not o.get('_P') and not o.get('P_us'):
        return 'Insufficient evidence', 'Low'
    bg = o.get('background_inconsistent_rate')
    if unattr or o.get('emulated_summary_matches_log') is False:
        return 'Insufficient evidence', 'Low'
    degenerate = [a for a in (o.get('adjacent_phase_ambiguities') or []) if a[2] <= (o.get('tolerance_us') or 250)]
    conflict = cyc_compare(o.get('printed_order'), o.get('robust_order')).startswith('CONFLICT')
    if degenerate or conflict:
        o['unaffected_blocked_by'] = 'degenerate phases' if degenerate else 'printed vs robust conflict without carry-over evidence'
        return 'Insufficient evidence', 'Low'
    if len(good_t) >= 2 and len(good_t) == len(tg) and (bg is None or bg <= 0.05):
        conf = 'High' if all((d.get('modal_support') or 0) >= 5 for d in tg) else 'Medium'
        return 'Unaffected', conf
    if len(tg) >= 1 and len(good_t) == len(tg) and n_ch == 2 and (bg is None or bg <= 0.05):
        return 'Unaffected', 'Medium'
    return 'Insufficient evidence', 'Low'

def fmt_list(x):
    return '-'.join(str(c) for c in x) if x else ''

def main():
    ap = argparse.ArgumentParser(description='Audit XN297Dump AUTO Phase-3 captures.')
    ap.add_argument('--attachments-dir', default=os.environ.get('XN297_ATTACHMENTS_DIR'),
                    help='Directory containing downloaded upstream GitHub attachments (listed in ../provenance/attachment_fetch_log_381.json).')
    ap.add_argument('--output-dir', default=HERE,
                    help='Directory to write CSV/JSON outputs (default: script directory).')
    args = ap.parse_args()
    out_dir = os.path.abspath(args.output_dir)
    os.makedirs(out_dir, exist_ok=True)
    uniq = gather(attachments_dir=args.attachments_dir)
    att_idx = attachment_url_index()
    items = []
    fps = {}
    for h, v in uniq.items():
        provs = v['provenance']
        meta = provenance_meta(provs)
        text = v['data'].decode('utf-8', 'replace')
        sessions = parse_sessions(text)
        v['n_sessions'] = len(sessions)
        for si, s in enumerate(sessions):
            o = analyze_session(s, meta[0] if meta else None)
            o['_label'] = '%s#%d' % (h[:8], si)
            o['tool_variant'] = ('(full cycle)' in text) or ('Keeping only RF channels with at least' in text)
            if o['tool_variant']: o['tool_layout'] = 'NON-STOCK XN297Dump variant (output format differs from upstream source)'
            fp = session_fingerprint(s) if s['blocks'] else None
            dup = fps.get(fp) if fp else None
            if fp and not dup: fps[fp] = o['_label']
            issue = meta[1] if meta else None
            if h[:8] in ('fee3e088', 'b5c66412'): issue = 542
            items.append({'sha': h, 'v': v, 'sess': s, 'si': si, 'out': o, 'meta': meta, 'issue': issue, 'dup': dup})
    cross_session_pass(items)
    rows = []; details = []
    for it in items:
        o, s, h = it['out'], it['sess'], it['sha']
        if o.get('blocks'):
            finalize_session(o, s)
            cls, conf = classify(o, s)
        else:
            cls, conf = 'Insufficient evidence', 'Low'
            o.update(printed_order=None, robust_order=None, contamination_evidence=[], status=o.get('status'))
        issue = it['issue']
        im = ISSUE_META.get(issue, ('?', '?', None, ''))
        fam = IN_FAMILY.get(h[:8])
        if h[:8] == '6dca3d9e': fam = None
        product, proto, up_order, up_ref = (fam[0], 'SGF22 family', fam[2], fam[3]) if fam else (im[0], im[1], im[2], im[3])
        idb = fam[1] if fam else None
        chans = [o.get('reference_channel')] + [d['tgt'] for d in o.get('blocks', []) if not d['self_block'] and d['n_samples'] > 0] if o.get('blocks') else []
        if up_order == 'ascending':
            up_order = ascending_like([c for c in (o.get('robust_order') or chans) if c is not None]) if chans and chans[0] is not None else None
            up_note = 'ascending traversal (upstream table)'
        else:
            up_note = ''
        if issue == 1120 and o.get('reference_channel') is not None:
            up_order = next((w for w in WPL_ORDERS if o['reference_channel'] in w), None)
        chset = None
        if fam and idb:
            if fam[2]: chset = fam[2]
            elif h[:8] == 'ad513d4f': chset = [24, 39, 55, 71]
            elif h[:8] == '4f911532': chset = [12, 27, 42, 57]
            elif h[:8] == 'fee3e088': chset = [55, 60, 66, 71]
        sel, m4 = mod4_prediction(idb, chset) if fam else (None, None)
        if h[:8] == 'fee3e088': sel, m4 = mod4_prediction(idb, [55, 60, 66, 71])
        ev = o.get('contamination_evidence', [])
        bl = o.get('blocks', [])
        early = ['%d@L%d(k=%d/%s,%s)' % (d['tgt'], d['header_line'], d['n_samples'], '/'.join(map(str, d['expected_full_count_by_carry'])), d['early_termination']) for d in bl if d['early_termination'] != 'no']
        oddc = ['%d@L%d(carry-in %s)' % (d['tgt'], d['header_line'], '/'.join(map(str, d['carry_in_states']))) for d in bl if d['odd_carry_in_possible']]
        susp = ['%d: L%d=%dus [%s; dev %sus%s]' % (e['tgt'], e['first_sample'][0], e['first_sample'][1], e['strength'], e['local_dev_us'],
                 ('; cross-exp %sus' % e['cross_session']['expected_phase_us']) if e.get('cross_session') else '') for e in ev]
        incons = sum(len(d.get('inconsistent_samples', [])) for d in bl if not d['self_block'])
        prov = '; '.join(p['path'] for p in it['v']['provenance'])
        src = ('#%s %s %s (corpus id %s)' % (it['meta'][1], it['meta'][0], it['meta'][2], it['meta'][3])) if it['meta'] else ''
        if h[:8] in ('fee3e088', 'b5c66412'): src = '#542 hexwell comments (paste preserved in SGF22_ANCESTRY/phase4/primary_sources/mp542_cx10; see SGF22_ANCESTRY/phase5/CX10_TEST_PROVENANCE.md)'
        notes = []
        if it['dup']: notes.append('Phase-3 data byte-identical to session %s (counted once)' % it['dup'])
        if o.get('index0_omitted_from_summary'): notes.append('index-0 channel %s has samples but is absent from the printed summary (post-190ebaef print-loop starts j=1 and restarts i at 1)' % bl[0]['tgt'])
        if o.get('emulated_summary_matches_log') is False: notes.append('printed summary NOT reproduced by emulation (non-stock output format or corrupted log)')
        if o.get('printed_order') and o.get('robust_order') and o['printed_order'] != o['robust_order'] and not o.get('defect_changes_printed_order'):
            notes.append('printed order differs from robust reconstruction for reasons other than the carry-over (see details)')
        if o.get('P_trusted_for_residues') is False and o.get('P_us'): notes.append('Phase-2 period %sus not consistent with Phase-3 magnitudes; raw-value clustering used' % o['P_us'])
        zero_blocks = [d['tgt'] for d in bl if not d['self_block'] and d['n_samples'] == 0]
        if zero_blocks: notes.append('kept channels with zero Phase-3 samples: %s (may leave packet_count odd if a reference packet was received before timeout, or even if no reference packet was received)' % zero_blocks)
        row = OrderedDict([
            ('audit_id', o['_label']), ('capture_sha256', h), ('capture_bytes', it['v']['bytes']), ('provenance_paths', prov), ('primary_source', src),
            ('issue', issue), ('product', product), ('protocol_subtype', proto), ('family_scope', 'in-family (SGF22)' if fam else 'out-of-family'),
            ('tx_id', ' '.join('%02X' % x for x in idb) if idb else ''), ('session_index', it['si']), ('phase3_marker_line', o.get('phase3_marker_line')),
            ('channel_list_line', o.get('channel_list_line')), ('tool_layout', o.get('tool_layout')), ('packet_limit', o.get('packet_limit')), ('packet_limit_basis', o.get('packet_limit_basis')),
            ('phase2_line_range', fmt_list(o.get('phase2_line_range'))), ('phase2_period_us', o.get('P_us')), ('period_source', o.get('P_source')), ('period_trusted', o.get('P_trusted_for_residues')),
            ('phase2_mode_packets_per_dwell', '%s/%s' % ((o.get('phase2_structure') or {}).get('mode'), (o.get('phase2_structure') or {}).get('m'))),
            ('intra_dwell_offsets_us', fmt_list(o.get('intra_dwell_offsets_us'))), ('tolerance_us', o.get('tolerance_us')),
            ('n_blocks', len(bl)), ('n_samples', sum(d['n_samples'] for d in bl)),
            ('early_terminated_blocks', '; '.join(early)), ('odd_carry_in_possible_blocks', '; '.join(oddc)),
            ('suspicious_first_samples', ' | '.join(susp)), ('off_lattice_samples_total', incons), ('background_off_lattice_rate', o.get('background_inconsistent_rate')),
            ('single_anomalous_minimum_determines_order', '; '.join('%d@L%d=%dus' % (x['tgt'], x['line'], x['t']) for x in (o.get('single_anomalous_minimum_determines_order') or []))),
            ('index0_omitted_from_summary', o.get('index0_omitted_from_summary')),
            ('printed_order', fmt_list(o.get('printed_order'))), ('emulated_summary_matches_log', o.get('emulated_summary_matches_log')),
            ('defect_free_emulated_order', fmt_list(o.get('defect_free_emulated_order'))), ('robust_order', fmt_list(o.get('robust_order'))),
            ('robust_phases_us', ' '.join('%s:%s' % kv for kv in (o.get('robust_phases_us') or {}).items())),
            ('robust_support', ' '.join('%s:%s' % kv for kv in (o.get('robust_support') or {}).items())),
            ('adjacent_phase_ambiguities', ' '.join('%s/%s:%s' % tuple(a) for a in (o.get('adjacent_phase_ambiguities') or []))),
            ('untimed_kept_channels', fmt_list(o.get('untimed_kept_channels'))),
            ('upstream_implementation', up_ref), ('upstream_order', fmt_list(up_order) + ((' (' + up_note + ')') if up_note else '')),
            ('printed_vs_upstream', cyc_compare(o.get('printed_order'), up_order)), ('robust_vs_upstream', cyc_compare(o.get('robust_order'), up_order)),
            ('mod4_selector', sel if sel is not None else ('N/A (out of family)' if not fam else 'N/A (identity or 4-channel set unknown)')),
            ('mod4_prediction', fmt_list(m4) if m4 else ('N/A (out of family)' if not fam else 'N/A')),
            ('printed_vs_mod4', cyc_compare(o.get('printed_order'), m4) if m4 else 'N/A'), ('robust_vs_mod4', cyc_compare(o.get('robust_order'), m4) if m4 else 'N/A'),
            ('classification', cls), ('confidence', conf), ('duplicate_of', it['dup'] or ''), ('notes', ' | '.join(notes)),
        ])
        rows.append(row)
        det = {k: v for k, v in o.items() if not k.startswith('_')}
        det.update(audit_id=o['_label'], capture_sha256=h, provenance=it['v']['provenance'], primary_source=src, classification=cls, confidence=conf,
                   duplicate_of=it['dup'], product=product, protocol_subtype=proto, upstream_implementation=up_ref, upstream_order=up_order,
                   mod4_selector=sel, mod4_prediction=m4)
        details.append(det)
    with open(os.path.join(out_dir, 'XN297DUMP_AUTO_DEFECT_AUDIT.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    inv = []
    for h, v in uniq.items():
        repo_paths = [p['path'] for p in v['provenance'] if p['path'].startswith('research/')]
        att_paths = [p['path'] for p in v['provenance'] if p['path'].startswith('attachments/')]
        urls = []
        att_shas = []
        for apath in att_paths:
            base = os.path.basename(apath.split('!')[0])
            info = att_idx.get(base)
            if info:
                if info['url'] not in urls: urls.append(info['url'])
                entry = f"{base}:{info['sha256']}"
                if entry not in att_shas: att_shas.append(entry)
        inv.append({
            'capture_sha256': h,
            'bytes': v['bytes'],
            'n_phase3_sessions': v.get('n_sessions', 0),
            'source_scope': 'repo' if repo_paths else 'external_attachment',
            'provenance_kinds': ';'.join(sorted({p['kind'] for p in v['provenance']})),
            'provenance_paths': '; '.join(p['path'] for p in v['provenance']),
            'upstream_attachment_urls': '; '.join(urls),
            'upstream_attachment_sha256s': '; '.join(att_shas),
        })
    with open(os.path.join(out_dir, 'corpus_inventory.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(inv[0].keys())); w.writeheader(); w.writerows(inv)
    summary = {'unique_captures': len(uniq), 'sessions': len(rows), 'duplicate_sessions': sum(1 for r in rows if r['duplicate_of']),
               'classification_counts_all_sessions': Counter(r['classification'] for r in rows),
               'classification_counts_unique_sessions': Counter(r['classification'] for r in rows if not r['duplicate_of']),
               'in_family_unique_sessions': sum(1 for r in rows if not r['duplicate_of'] and r['family_scope'].startswith('in')),
               'out_of_family_unique_sessions': sum(1 for r in rows if not r['duplicate_of'] and r['family_scope'].startswith('out'))}
    json.dump({'generated_by': os.path.basename(__file__),
               'corpus_sources': {'repo_research_dir': 'research/', 'corpus_snapshot': CORPUS_SNAPSHOT_REL, 'external_attachments_included': bool(args.attachments_dir)},
               'upstream_head_for_comparison': '85810ab2 (2026-12-16)',
               'summary': summary, 'sessions': details}, open(os.path.join(out_dir, 'xn297dump_auto_audit_details.json'), 'w'), indent=1, default=str)
    print(json.dumps(summary, indent=1, default=str))

if __name__ == '__main__':
    main()
